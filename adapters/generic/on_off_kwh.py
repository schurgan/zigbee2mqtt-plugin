import domoticz
from adapters.on_off_switch_adapter import OnOffSwitchAdapter
from devices.sensor.power import PowerSensor


class OnOffKwhAdapter(OnOffSwitchAdapter):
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
        # The former combined power/energy kWh child is obsolete.
        domoticz.delete_unit_alias(parent_id, "kwh")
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

        direct_power = raw.get('power')
        if isinstance(direct_power, (int, float)):
            return message

        if self._last_voltage is not None and self._last_current is not None:
            raw['power'] = self._last_voltage * self._last_current

        return message
