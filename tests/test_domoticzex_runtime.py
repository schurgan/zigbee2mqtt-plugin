import importlib
import json
import sys
import types
import unittest


class FakeUnit:
    def __init__(self, parent_id, unit, **kwargs):
        self.parent_id = parent_id
        self.Unit = unit
        self.__dict__.update(kwargs)
        self.nValue = 0
        self.sValue = ""

    def Update(self, **kwargs):
        self.last_update_options = kwargs
        self.update_count = getattr(self, "update_count", 0) + 1
        return None

    def Delete(self):
        parent = fake_plugin.Devices[self.parent_id]
        parent.Units.pop(self.Unit, None)


class FakeUnitBuilder:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def Create(self):
        parent_id = self.kwargs["DeviceID"]
        unit = self.kwargs["Unit"]
        parent = fake_plugin.Devices.setdefault(
            parent_id, types.SimpleNamespace(Units={})
        )
        parent.Units[unit] = FakeUnit(
            parent_id,
            unit,
            **{key: value for key, value in self.kwargs.items()
               if key not in ("DeviceID", "Unit")}
        )


class FakeDomoticzEx(types.ModuleType):
    def __init__(self):
        super().__init__("DomoticzEx")
        self.config = {}
        self.fail_configuration_writes = False

    def Configuration(self, value=None):
        if value is None:
            return dict(self.config)
        if not self.fail_configuration_writes:
            self.config = dict(value)
        return dict(self.config)

    def Unit(self, **kwargs):
        return FakeUnitBuilder(**kwargs)

    def Log(self, message):
        pass

    def Error(self, message):
        pass

    def Debug(self, message):
        pass


fake_plugin = types.ModuleType("plugin")
fake_plugin.Devices = {}
fake_plugin.Parameters = {
    "Mode2": "",
    "Mode4": "Yes",
    "Mode5": "Yes",
}


class DomoticzExRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old_domoticzex = sys.modules.get("DomoticzEx")
        cls.old_plugin = sys.modules.get("plugin")
        cls.old_domoticz = sys.modules.pop("domoticz", None)

        sys.modules["DomoticzEx"] = FakeDomoticzEx()
        sys.modules["plugin"] = fake_plugin
        cls.runtime = importlib.import_module("domoticz")
        cls.api_module = importlib.import_module("api.api")

    @classmethod
    def tearDownClass(cls):
        sys.modules.pop("domoticz", None)
        if cls.old_domoticzex is None:
            sys.modules.pop("DomoticzEx", None)
        else:
            sys.modules["DomoticzEx"] = cls.old_domoticzex
        if cls.old_plugin is None:
            sys.modules.pop("plugin", None)
        else:
            sys.modules["plugin"] = cls.old_plugin
        if cls.old_domoticz is not None:
            sys.modules["domoticz"] = cls.old_domoticz

    def setUp(self):
        fake_plugin.Devices.clear()
        sys.modules["DomoticzEx"].config.clear()
        sys.modules["DomoticzEx"].fail_configuration_writes = False

    def test_persistent_assignment_and_unit_lifecycle(self):
        parent = "Z2MEX_00124b001234abcd"

        self.assertEqual(self.runtime.reserve_unit(parent, "endpoint_state"), 1)
        self.assertEqual(self.runtime.reserve_unit(parent, "battery"), 2)
        self.assertEqual(self.runtime.reserve_unit(parent, "endpoint_state"), 1)

        unit = self.runtime.create_unit(
            1, parent, "Test switch", TypeName="Switch", Image=1
        )
        self.assertIs(unit, self.runtime.get_unit(parent, 1))
        self.assertEqual(unit.Name, "Test switch")
        self.assertEqual(unit.TypeName, "Switch")

        self.runtime.update_device(unit, {"nValue": 1, "sValue": "On"})
        self.assertEqual(unit.nValue, 1)
        self.assertEqual(unit.sValue, "On")

        self.assertTrue(self.runtime.delete_unit(parent, 1))
        self.assertIsNone(self.runtime.get_unit(parent, 1))

        self.assertEqual(self.runtime.reserve_unit(parent, "endpoint_state"), 1)
        recreated = self.runtime.create_unit(1, parent, "Test switch again", TypeName="Switch")
        self.assertIs(recreated, self.runtime.get_unit(parent, 1))
        self.assertEqual(recreated.Name, "Test switch again")

    def test_unit_lookup_reuses_string_keyed_domoticzex_units(self):
        parent = "Z2MEX_00124b001234abcd"
        existing = FakeUnit(parent, 4, Name="Existing power", TypeName="Custom")
        fake_plugin.Devices[parent] = types.SimpleNamespace(Units={"4": existing})

        self.assertIs(self.runtime.get_unit(parent, 4), existing)
        self.assertIs(
            self.runtime.create_unit(4, parent, "Existing power", TypeName="Custom"),
            existing
        )
        self.assertTrue(self.runtime.delete_unit(parent, 4))
        self.assertIsNone(self.runtime.get_unit(parent, 4))

    def test_create_unit_refreshes_stale_parent_before_creating(self):
        parent_id = "Z2MEX_00124b001234abcd"
        existing = FakeUnit(parent_id, 3, Name="Existing power", TypeName="Custom")
        refresh_calls = []

        def refresh():
            refresh_calls.append(True)
            parent.Units[3] = existing

        parent = types.SimpleNamespace(Units={}, Refresh=refresh)
        fake_plugin.Devices[parent_id] = parent

        resolved = self.runtime.create_unit(
            3, parent_id, "Existing power", TypeName="Custom"
        )

        self.assertIs(resolved, existing)
        self.assertEqual(len(refresh_calls), 1)
        self.assertEqual(parent.Units[3].Name, "Existing power")

    def test_conflicting_switch_migration_preserves_working_unit_and_archives_legacy(self):
        parent = "Z2MEX_00124b001234abcd"
        legacy = FakeUnit(parent, 1, Name="Older switch", TypeName="Switch")
        duplicate = FakeUnit(parent, 2, Name="New duplicate switch", TypeName="Switch")
        fake_plugin.Devices[parent] = types.SimpleNamespace(
            Units={1: legacy, 2: duplicate}
        )
        self.runtime.save_unit_assignments(parent, {"state": 1, "switch": 2})

        result = self.runtime.migrate_unit_alias(parent, "state", "switch")

        self.assertEqual(result, "restored_legacy")
        assignments = self.runtime.get_unit_assignments(parent)
        self.assertEqual(assignments["switch"], 1)
        self.assertEqual(assignments["_legacy_duplicate_switch_2"], 2)
        self.assertIs(self.runtime.get_unit(parent, 1), legacy)
        self.assertIs(self.runtime.get_unit(parent, 2), duplicate)

        # The real plug adapter must use the history-bearing Unit 1 and keep
        # the duplicate Unit 2 reserved and untouched.
        from adapters.generic.plug import PlugAdapter
        adapter = PlugAdapter(fake_plugin.Devices)
        adapter.name = "Test plug"
        adapter.zigbee_device = {
            "type": "Router",
            "ieee_address": "0x00124b001234abcd",
            "friendly_name": "Test plug",
            "definition": {
                "model": "Test plug",
                "exposes": [{"type": "binary", "name": "state", "access": 3}]
            }
        }
        adapter.register()
        self.assertIs(adapter.switch.get_device(), legacy)
        self.assertIs(self.runtime.get_unit(parent, 2), duplicate)
        self.assertEqual(
            self.runtime.get_unit_for_alias(parent, "_legacy_duplicate_switch_2"),
            2
        )
        # Both physical Units remain accounted for, so allocation is safe.
        self.assertEqual(self.runtime.reserve_unit(parent, "power"), 4)

    def test_conflicting_switch_migration_supports_arbitrary_unit_numbers(self):
        parent = "Z2MEX_00124b001234abcd"
        for legacy_unit, duplicate_unit in ((5, 9), (3, 7), (12, 4)):
            with self.subTest(legacy_unit=legacy_unit, duplicate_unit=duplicate_unit):
                fake_plugin.Devices.clear()
                sys.modules["DomoticzEx"].config.clear()
                legacy = FakeUnit(parent, legacy_unit, Name="History switch", TypeName="Switch")
                duplicate = FakeUnit(parent, duplicate_unit, Name="New duplicate", TypeName="Switch")
                fake_plugin.Devices[parent] = types.SimpleNamespace(
                    Units={legacy_unit: legacy, duplicate_unit: duplicate}
                )
                self.runtime.save_unit_assignments(
                    parent, {"state": legacy_unit, "switch": duplicate_unit}
                )

                result = self.runtime.migrate_unit_alias(parent, "state", "switch")

                archive_alias = "_legacy_duplicate_switch_" + str(duplicate_unit)
                assignments = self.runtime.get_unit_assignments(parent)
                self.assertEqual(result, "restored_legacy")
                self.assertEqual(assignments["switch"], legacy_unit)
                self.assertEqual(assignments[archive_alias], duplicate_unit)
                self.assertIs(self.runtime.get_unit(parent, legacy_unit), legacy)
                self.assertIs(self.runtime.get_unit(parent, duplicate_unit), duplicate)
                self.assertEqual(self.runtime.reserve_unit(parent, "power"), 1)

    def test_delete_unit_alias_removes_only_selected_plugin_unit(self):
        parent = "Z2MEX_00124b001234abcd"
        for alias in ("state", "signal", "volt", "ampere", "kwh"):
            unit = self.runtime.reserve_unit(parent, alias)
            self.runtime.create_unit(unit, parent, alias, TypeName="Custom")

        self.assertTrue(self.runtime.delete_unit_alias(parent, "volt"))
        self.assertIsNone(self.runtime.get_unit(parent, 3))
        self.assertIsNotNone(self.runtime.get_unit(parent, 1))
        self.assertIsNotNone(self.runtime.get_unit(parent, 2))
        self.assertEqual(self.runtime.get_unit_for_alias(parent, "volt"), None)
        self.assertFalse(self.runtime.delete_unit_alias(parent, "volt"))

    def test_metadata_update_can_skip_history_logging(self):
        parent = "Z2MEX_00124b001234abcd"
        unit = self.runtime.create_unit(1, parent, "Test sensor", TypeName="Custom")

        self.runtime.update_device(
            unit, {"SignalLevel": 7, "BatteryLevel": 90}, log=False
        )
        self.assertEqual(unit.SignalLevel, 7)
        self.assertEqual(unit.BatteryLevel, 90)
        self.assertEqual(unit.last_update_options["Log"], False)

        self.runtime.update_device(unit, {"nValue": 1, "sValue": "On"}, log=True)
        self.assertEqual(unit.last_update_options["Log"], True)

    def test_handle_message_separates_all_primary_fields_from_metadata(self):
        from devices.device import Device

        class TestDevice(Device):
            def get_numeric_value(self, value, device):
                return int(value)

            def get_string_value(self, value, device):
                return str(value)

            def get_device_args(self, value, device, message):
                return {
                    "nValue": self.get_numeric_value(value, device),
                    "sValue": self.get_string_value(value, device),
                    "Level": message.raw.get("level", 0),
                }

        class Message:
            def __init__(self, raw, battery=None, signal=None):
                self.raw = raw
                self.battery = battery
                self.signal = signal

            def get_battery_level(self):
                return self.battery

            def get_signal_level(self):
                return self.signal

        data = {
            "ieee_addr": "0x00124b001234abcd",
            "friendly_name": "Test device",
        }
        device_logic = TestDevice(fake_plugin.Devices, "state", "state")
        parent = self.runtime.get_parent_device_id(data)
        unit_number = self.runtime.reserve_unit(parent, "state")
        unit = self.runtime.create_unit(
            unit_number, parent, "Test device", TypeName="Custom"
        )
        device_logic._set_device_context(data)
        unit.nValue = 1
        unit.sValue = "1"
        unit.Level = 10
        unit.BatteryLevel = 80
        unit.SignalLevel = 4

        device_logic.handle_message(data, Message({}, battery=80, signal=8))
        self.assertEqual(unit.SignalLevel, 8)
        self.assertEqual(unit.last_update_options["Log"], False)
        self.assertEqual(unit.update_count, 1)

        device_logic.handle_message(data, Message({}, battery=80, signal=8))
        self.assertEqual(unit.update_count, 1)

        device_logic.handle_message(data, Message(
            {"state": 1, "level": 20}, battery=80, signal=8
        ))
        self.assertEqual(unit.Level, 20)
        self.assertEqual(unit.last_update_options["Log"], True)
        self.assertEqual(unit.update_count, 2)

        device_logic.handle_message(data, Message(
            {"state": 0, "level": 20}, battery=80, signal=8
        ))
        self.assertEqual(unit.nValue, 0)
        self.assertEqual(unit.last_update_options["Log"], True)
        self.assertEqual(unit.update_count, 3)

    def test_switch_ignores_metadata_and_unchanged_state_updates(self):
        from devices.switch.on_off_switch import OnOffSwitch

        class Message:
            def __init__(self, raw, battery=None, signal=None):
                self.raw = raw
                self.battery = battery
                self.signal = signal

            def get_battery_level(self):
                return self.battery

            def get_signal_level(self):
                return self.signal

        data = {
            "ieee_addr": "0x00124b001234abcd",
            "friendly_name": "Test socket",
        }
        switch = OnOffSwitch(fake_plugin.Devices, "state", "state")
        parent = self.runtime.get_parent_device_id(data)
        unit_number = self.runtime.reserve_unit(parent, "state")
        unit = self.runtime.create_unit(
            unit_number, parent, "Test socket", TypeName="Switch"
        )
        switch._set_device_context(data)
        unit.nValue = 1
        unit.sValue = "On"
        unit.BatteryLevel = 80
        unit.SignalLevel = 4

        switch.handle_message(data, Message({}, battery=80, signal=8))
        switch.handle_message(data, Message({"state": "ON"}, battery=80, signal=9))
        self.assertEqual(getattr(unit, "update_count", 0), 0)
        self.assertEqual(unit.nValue, 1)
        self.assertEqual(unit.sValue, "On")

        switch.handle_message(data, Message({"state": "OFF"}, battery=80, signal=9))
        self.assertEqual(unit.update_count, 1)
        self.assertEqual(unit.nValue, 0)
        self.assertEqual(unit.sValue, "Off")
        self.assertTrue(unit.last_update_options["Log"])

    def test_generic_plug_detection_uses_writable_state_and_plug_features(self):
        from devices_manager import is_generic_plug

        socket = {
            "definition": {
                "exposes": [
                    {"type": "switch", "features": [
                        {"type": "binary", "name": "state", "access": 3},
                        {"type": "enum", "name": "power_outage_memory", "access": 1},
                    ]}
                ]
            }
        }
        self.assertTrue(is_generic_plug(socket))

        metered_socket = {
            "definition": {
                "exposes": [
                    {"type": "binary", "name": "state", "access": 3},
                    {"type": "numeric", "name": "voltage", "access": 1},
                    {"type": "numeric", "name": "current", "access": 1},
                ]
            }
        }
        self.assertTrue(is_generic_plug(metered_socket))

        ordinary_switch = {
            "definition": {
                "exposes": [
                    {"type": "binary", "name": "state", "access": 3},
                    {"type": "numeric", "name": "linkquality", "access": 1},
                ]
            }
        }
        self.assertFalse(is_generic_plug(ordinary_switch))

        read_only_sensor = {
            "definition": {
                "exposes": [
                    {"type": "binary", "name": "state", "access": 1},
                    {"type": "numeric", "name": "power", "access": 1},
                ]
            }
        }
        self.assertFalse(is_generic_plug(read_only_sensor))

    def test_plug_with_energy_counter_creates_kwh_meter_not_custom_sensor(self):
        from adapters.generic.plug import PlugAdapter

        adapter = PlugAdapter(fake_plugin.Devices)
        adapter.name = "Metered plug"
        adapter.zigbee_device = {
            "type": "Router",
            "ieee_address": "0x00124b001234abcd",
            "friendly_name": "Metered plug",
            "definition": {
                "model": "Metered plug",
                "exposes": [
                    {"type": "binary", "name": "state", "access": 3},
                    {"type": "numeric", "name": "power", "access": 1},
                    {"type": "numeric", "name": "energy", "access": 1},
                ]
            }
        }

        adapter.register()

        parent = self.runtime.get_parent_device_id(adapter._get_legacy_device_data())
        power_unit = self.runtime.get_unit_for_alias(parent, "power")
        meter = self.runtime.get_unit(parent, power_unit)
        self.assertIsNotNone(meter)
        self.assertEqual(meter.TypeName, "kWh")
        self.assertEqual(meter.Options["EnergyMeterMode"], "1")

    def test_replacing_custom_power_sensor_preserves_old_unit_and_history(self):
        from adapters.generic.plug import PlugAdapter

        parent = "Z2MEX_00124b001234abcd"
        old_power = FakeUnit(parent, 5, Name="Metered plug (Power)", TypeName="Custom")
        fake_plugin.Devices[parent] = types.SimpleNamespace(Units={5: old_power})
        self.runtime.save_unit_assignments(parent, {"power": 5})

        adapter = PlugAdapter(fake_plugin.Devices)
        adapter.name = "Metered plug"
        adapter.zigbee_device = {
            "type": "Router",
            "ieee_address": "0x00124b001234abcd",
            "friendly_name": "Metered plug",
            "definition": {
                "model": "Metered plug",
                "exposes": [
                    {"type": "binary", "name": "state", "access": 3},
                    {"type": "numeric", "name": "power", "access": 1},
                    {"type": "numeric", "name": "energy", "access": 1},
                ]
            }
        }

        adapter.register()

        archive_alias = "_legacy_duplicate_power_5"
        self.assertEqual(self.runtime.get_unit_for_alias(parent, archive_alias), 5)
        self.assertIs(self.runtime.get_unit(parent, 5), old_power)
        new_power_unit = self.runtime.get_unit_for_alias(parent, "power")
        self.assertNotEqual(new_power_unit, 5)
        self.assertEqual(self.runtime.get_unit(parent, new_power_unit).TypeName, "kWh")

    def test_re_registering_existing_energy_meter_never_allocates_duplicate_power_unit(self):
        from adapters.generic.plug import PlugAdapter

        data = {
            "type": "Router",
            "ieee_address": "0x00124b001234abcd",
            "friendly_name": "Metered plug",
            "definition": {
                "model": "Metered plug",
                "exposes": [
                    {"type": "binary", "name": "state", "access": 3},
                    {"type": "numeric", "name": "power", "access": 1},
                    {"type": "numeric", "name": "energy", "access": 1},
                ]
            }
        }

        first = PlugAdapter(fake_plugin.Devices)
        first.name = data["friendly_name"]
        first.zigbee_device = data
        first.register()

        parent = self.runtime.get_parent_device_id({
            "ieee_addr": data["ieee_address"],
            "friendly_name": data["friendly_name"],
        })
        original_assignments = self.runtime.get_unit_assignments(parent)
        original_units = sorted(original_assignments.values())
        original_unit = original_assignments["power"]
        meter = self.runtime.get_unit(parent, original_unit)
        self.assertIsNotNone(meter)
        self.assertEqual(meter.TypeName, "kWh")

        # DomoticzEx can report a different TypeName for the same energy
        # meter. EnergyMeterMode must prevent the legacy migration path.
        meter.TypeName = "Usage"
        meter.Options = {"EnergyMeterMode": "1"}

        second = PlugAdapter(fake_plugin.Devices)
        second.name = data["friendly_name"]
        second.zigbee_device = data
        second.register()

        self.assertEqual(self.runtime.get_unit_for_alias(parent, "power"), original_unit)
        self.assertIs(self.runtime.get_unit(parent, original_unit), meter)
        self.assertEqual(
            self.runtime.get_unit_assignments(parent),
            original_assignments
        )
        self.assertEqual(sorted(fake_plugin.Devices[parent].Units.keys()), original_units)

        # An absent TypeName is also ambiguous and must not trigger migration.
        meter.TypeName = None
        meter.Options = {}
        third = PlugAdapter(fake_plugin.Devices)
        third.name = data["friendly_name"]
        third.zigbee_device = data
        third.register()
        self.assertEqual(self.runtime.get_unit_for_alias(parent, "power"), original_unit)
        self.assertEqual(
            self.runtime.get_unit_assignments(parent),
            original_assignments
        )
        self.assertEqual(sorted(fake_plugin.Devices[parent].Units.keys()), original_units)

    def test_plug_power_prefers_direct_value_and_calculates_fallback(self):
        from adapters.generic.plug import PlugAdapter
        from zigbee_message import ZigbeeMessage

        adapter = PlugAdapter(fake_plugin.Devices)

        converted = adapter.convert_message(
            ZigbeeMessage({"voltage": 230, "current": 0.5})
        )
        self.assertEqual(converted.raw["power"], 115.0)

        converted = adapter.convert_message(ZigbeeMessage({"current": 1.0}))
        self.assertEqual(converted.raw["power"], 230.0)

        converted = adapter.convert_message(
            ZigbeeMessage({"voltage": 230, "current": 2.0, "power": 321})
        )
        self.assertEqual(converted.raw["power"], 321)

    def test_refuses_unmapped_existing_units(self):
        parent = "Z2MEX_00124b001234abcd"
        self.runtime.create_unit(7, parent, "Foreign unit", TypeName="Text")

        with self.assertRaises(RuntimeError):
            self.runtime.reserve_unit(parent, "new_alias")

    def test_parent_ids_are_scoped_and_separate(self):
        first = "Z2MEX_00124b001234abcd"
        second = "Z2MEX_00124b00abcdef12"

        self.assertEqual(self.runtime.reserve_unit(first, "state"), 1)
        self.assertEqual(self.runtime.reserve_unit(second, "state"), 1)
        self.assertEqual(self.runtime.get_unit_for_alias(first, "state"), 1)
        self.assertEqual(self.runtime.get_unit_for_alias(second, "state"), 1)

    def test_api_transport_uses_isolated_domoticzex_parent_and_unit(self):
        api = self.api_module.API(fake_plugin.Devices, lambda command, data: None)
        transport = self.runtime.get_unit("Z2MEX_API", 1)

        self.assertIsNotNone(transport)
        self.assertEqual(transport.Name, "Zigbee2MQTT API Transport")

        transport.sValue = json.dumps({
            "type": "request",
            "requestId": "test-1",
            "command": "does_not_exist",
            "params": {}
        })
        self.assertTrue(api.handle_device_modified("Z2MEX_API", 1))
        response = json.loads(transport.sValue)
        self.assertEqual(response["requestId"], "test-1")
        self.assertTrue(response["isError"])
        self.assertEqual(response["payload"], "unknown command")
        self.assertFalse(api.handle_device_modified("Z2MEX_OTHER", 1))

    def test_more_than_255_widgets_fit_across_independent_parents(self):
        total = 0
        for parent_index in range(130):
            parent = "Z2MEX_" + format(parent_index, "016x")
            self.assertEqual(self.runtime.reserve_unit(parent, "state"), 1)
            self.assertEqual(self.runtime.reserve_unit(parent, "battery"), 2)
            total += 2

        self.assertGreater(total, 255)
        self.assertEqual(total, 260)
        self.assertEqual(
            self.runtime.get_unit_for_alias("Z2MEX_" + format(129, "016x"), "battery"),
            2
        )

    def test_unit_is_not_allocated_when_configuration_write_fails(self):
        domoticz_ex = sys.modules["DomoticzEx"]
        domoticz_ex.fail_configuration_writes = True

        with self.assertRaises(RuntimeError):
            self.runtime.reserve_unit("Z2MEX_00124b001234abcd", "state")

        self.assertEqual(domoticz_ex.config, {})
        self.assertEqual(fake_plugin.Devices, {})


if __name__ == "__main__":
    unittest.main()
