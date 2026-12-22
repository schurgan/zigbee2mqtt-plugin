import importlib
import sys
import types
import unittest


class FakeDomoticzEx(types.ModuleType):
    def __init__(self):
        super().__init__("DomoticzEx")
        self.config = {}

    def Configuration(self, value=None):
        if value is None:
            return dict(self.config)
        self.config = dict(value)
        return dict(self.config)

    def Log(self, message):
        pass

    def Error(self, message):
        pass

    def Debug(self, message):
        pass


class LegacyAliasMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old_domoticzex = sys.modules.get("DomoticzEx")
        cls.old_plugin = sys.modules.get("plugin")
        cls.old_domoticz = sys.modules.pop("domoticz", None)
        sys.modules["DomoticzEx"] = FakeDomoticzEx()
        fake_plugin = types.ModuleType("plugin")
        fake_plugin.Devices = {}
        fake_plugin.Parameters = {"Mode2": "", "Mode4": "Yes", "Mode5": "Yes"}
        sys.modules["plugin"] = fake_plugin
        cls.runtime = importlib.import_module("domoticz")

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
        sys.modules["DomoticzEx"].config.clear()

    def test_legacy_state_alias_moves_to_switch_without_renumbering(self):
        parent = "Z2MEX_00158d0000286be27"
        key = "zigbee2mqtt.domoticzex.units." + parent
        sys.modules["DomoticzEx"].config[key] = {"state": 1, "signal": 3, "power": 4}

        result = self.runtime.migrate_unit_alias(parent, "state", "switch")

        self.assertEqual(result, "migrated")
        self.assertEqual(
            self.runtime.get_unit_assignments(parent),
            {"switch": 1, "signal": 3, "power": 4}
        )
        self.assertEqual(self.runtime.get_unit_for_alias(parent, "switch"), 1)

    def test_same_unit_aliases_merge_without_changing_unit(self):
        parent = "Z2MEX_00158d0000286be27"
        key = "zigbee2mqtt.domoticzex.units." + parent
        sys.modules["DomoticzEx"].config[key] = {"state": 1, "switch": 1}

        result = self.runtime.migrate_unit_alias(parent, "state", "switch")

        self.assertEqual(result, "merged")
        self.assertEqual(self.runtime.get_unit_assignments(parent), {"switch": 1})

    def test_conflict_restores_history_bearing_legacy_unit_and_archives_duplicate(self):
        parent = "Z2MEX_00158d0000286be27"
        key = "zigbee2mqtt.domoticzex.units." + parent
        sys.modules["DomoticzEx"].config[key] = {"state": 1, "switch": 2}

        result = self.runtime.migrate_unit_alias(parent, "state", "switch")

        self.assertEqual(result, "restored_legacy")
        self.assertEqual(
            self.runtime.get_unit_assignments(parent),
            {"switch": 1, "_legacy_duplicate_switch_2": 2}
        )
        self.assertEqual(self.runtime.get_unit_for_alias(parent, "switch"), 1)
        self.assertEqual(
            self.runtime.get_unit_for_alias(parent, "_legacy_duplicate_switch_2"), 2
        )


if __name__ == "__main__":
    unittest.main()
