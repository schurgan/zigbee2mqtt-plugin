from adapters.on_off_switch_adapter import OnOffSwitchAdapter
from devices.sensor.power import PowerSensor


class OnOffKwhAdapter(OnOffSwitchAdapter):
    def __init__(self, devices):
        super().__init__(devices)
        self._last_voltage = None
        self._last_current = None
        self.devices.append(PowerSensor(devices, 'power', 'power', ' (Power)'))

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
            # Approximation of apparent power; actual active power needs power factor.
            raw['power'] = self._last_voltage * self._last_current

        return message
