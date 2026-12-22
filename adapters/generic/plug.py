import domoticz
from adapters.on_off_switch_adapter import OnOffSwitchAdapter
from devices.sensor.power import PowerSensor


def _iter_features(exposes):
    for item in exposes or []:
        if not isinstance(item, dict):
            continue
        yield item
        yield from _iter_features(item.get('features', []))


class PlugAdapter(OnOffSwitchAdapter):
    """Model-independent smart-plug adapter: state, optional power, and link quality only."""

    ALLOWED_ALIASES = {'switch', 'state', 'signal', 'power'}

    def __init__(self, devices):
        super().__init__(devices)
        self._last_voltage = None
        self._last_current = None
        self._power_properties = {}
        self.power_sensor = None

    def register(self):
        device_data = self._get_legacy_device_data()
        if device_data is None:
            return

        definition = self.zigbee_device.get('definition', {})
        features = list(_iter_features(definition.get('exposes', [])))
        names = {feature.get('name') for feature in features}

        # Keep a power child only when the device can report or derive power.
        has_power = bool(names.intersection({'power', 'voltage', 'current'}))
        if has_power:
            self.power_sensor = PowerSensor(
                domoticz.get_devices(), 'power', 'power', ' (Power)'
            )
            self.devices.append(self.power_sensor)

        for feature in features:
            name = feature.get('name')
            prop = feature.get('property')
            if name in {'power', 'voltage', 'current'} and prop:
                self._power_properties[name] = prop

        parent_id = domoticz.get_parent_device_id(device_data)

        # Remove every obsolete plugin-owned child, not just known legacy aliases.
        # This also removes the old truncated "power" selector for power_outage_memory.
        for alias in list(domoticz.get_unit_assignments(parent_id)):
            if alias not in self.ALLOWED_ALIASES:
                domoticz.delete_unit_alias(parent_id, alias)

        power_unit = domoticz.get_unit_for_alias(parent_id, 'power')
        if power_unit is not None:
            old_power = domoticz.get_unit(parent_id, power_unit)
            old_name = str(getattr(old_power, 'Name', '')).lower()
            old_type = getattr(old_power, 'TypeName', None)
            if old_power is not None and (
                old_type != 'Custom'
                or 'outage' in old_name
                or 'memory' in old_name
                or 'energy' in old_name
            ):
                domoticz.delete_unit_alias(parent_id, 'power')

        super().register()

    def convert_message(self, message):
        message = super().convert_message(message)
        raw = message.raw

        # Normalize device-specific expose properties to the common Zigbee2MQTT names.
        for name, prop in self._power_properties.items():
            if name not in raw and prop in raw:
                raw[name] = raw[prop]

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
            # U × I is apparent power (VA), not measured active power (W).
            raw['power'] = self._last_voltage * self._last_current

        return message
