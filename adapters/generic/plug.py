import domoticz
from adapters.on_off_switch_adapter import OnOffSwitchAdapter
from devices.sensor.power import PowerSensor


class PlugAdapter(OnOffSwitchAdapter):
    LEGACY_ALIASES = ("volt", "ampere", "kwh")

    def __init__(self, devices):
        super().__init__(devices)
        self._last_voltage = None
        self._last_current = None
        self.devices.append(PowerSensor(devices, 'power', 'power', ' (Power)'))

    def register(self):
        device_data = self._get_legacy_device_data()
        if device_data is None:
            return

        parent_id = domoticz.get_parent_device_id(device_data)

        # Remove only legacy child units created by the former plug adapters.
        # A previous "power" unit was a kWh meter; replace it with a W sensor.
        for alias in self.LEGACY_ALIASES:
            domoticz.delete_unit_alias(parent_id, alias)

        old_power = domoticz.get_unit(
            parent_id, domoticz.get_unit_for_alias(parent_id, "power")
        ) if domoticz.get_unit_for_alias(parent_id, "power") is not None else None
        if old_power is not None and getattr(old_power, "TypeName", None) == "kWh":
            domoticz.delete_unit_alias(parent_id, "power")

        super().register()

    def convert_message(self, message):
        message = super().convert_message(message)
        raw = message.raw

        voltage = raw.get('voltage')
        current = raw.get('current')

        if isinstance(voltage, (int, float)) and voltage > 0:
            self._last_voltage = float(voltage)
        if isinstance(current, (int, float)) and current >= 0:
            self._last_current = float(current)

        # A measured active-power value is authoritative.
        direct_power = raw.get('power')
        if isinstance(direct_power, (int, float)):
            return message

        # Without power factor this is apparent power (VA), only an estimate
        # of active power in W. Publish it in the same single Power child.
        if self._last_voltage is not None and self._last_current is not None:
            raw['power'] = self._last_voltage * self._last_current

        return message
