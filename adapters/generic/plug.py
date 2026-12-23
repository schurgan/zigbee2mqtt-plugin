import domoticz
from adapters.on_off_switch_adapter import OnOffSwitchAdapter
from devices.sensor.kwh import KwhSensor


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

        has_power = bool(names.intersection({'power', 'voltage', 'current'}))
        has_energy = 'energy' in names

        # Domoticz kWh meters require both instantaneous power (W) and a
        # cumulative energy counter (Wh). Do not create a Custom/W sensor or
        # fabricate energy when the Zigbee device does not expose that counter.
        if has_power and has_energy:
            self.power_sensor = KwhSensor(
                domoticz.get_devices(), 'power', ['power', 'energy'], ' (Power)'
            )
            self.devices.append(self.power_sensor)
        elif has_power:
            domoticz.debug(
                'Plug ' + str(self.name)
                + ' exposes power but no cumulative energy counter; skipping kWh meter.'
            )

        for feature in features:
            name = feature.get('name')
            prop = feature.get('property')
            if name in {'power', 'voltage', 'current', 'energy'} and prop:
                self._power_properties[name] = prop

        parent_id = domoticz.get_parent_device_id(device_data)

        # Older plugin versions used "state" for the switch alias. Move that
        # assignment to the current "switch" alias, retaining the exact Unit
        # number and therefore its Domoticz identity/history/links.
        migration = domoticz.migrate_unit_alias(parent_id, 'state', 'switch')
        if migration == 'migrated':
            domoticz.debug(
                'Migrated legacy state Unit to switch for ' + parent_id
            )
        elif migration == 'merged':
            domoticz.debug(
                'Merged identical legacy state/switch assignment for ' + parent_id
            )
        elif migration == 'restored_legacy':
            active_unit = domoticz.get_unit_for_alias(parent_id, 'switch')
            domoticz.debug(
                'Restored legacy history-bearing switch Unit ' + str(active_unit)
                + ' for ' + parent_id
                + '; the duplicate Unit remains archived and untouched.'
            )
        elif migration == 'conflict':
            old_unit = domoticz.get_unit_for_alias(parent_id, 'state')
            new_unit = domoticz.get_unit_for_alias(parent_id, 'switch')
            domoticz.error(
                'Conflicting legacy state and switch Units for ' + parent_id
                + ' (state=' + str(old_unit) + ', switch=' + str(new_unit)
                + '). Both Units were retained; no automatic deletion performed.'
            )

        # Keep archived duplicate assignments reserved. They must not be
        # deleted or treated as unmanaged while the active alias is repaired.
        for alias in list(domoticz.get_unit_assignments(parent_id)):
            if alias.startswith('_legacy_duplicate_'):
                continue
            if alias not in self.ALLOWED_ALIASES:
                domoticz.delete_unit_alias(parent_id, alias)

        power_unit = domoticz.get_unit_for_alias(parent_id, 'power')
        if self.power_sensor is not None and power_unit is not None:
            old_power = domoticz.get_unit(parent_id, power_unit)
            old_type = getattr(old_power, 'TypeName', None)
            old_options = getattr(old_power, 'Options', None) or {}
            energy_meter_mode = (
                old_options.get('EnergyMeterMode')
                if isinstance(old_options, dict) else None
            )
            is_kwh_meter = (
                str(old_type or '').strip().lower() == 'kwh'
                or str(energy_meter_mode or '').strip().lower() in {'1', 'true', 'yes'}
            )

            # Only migrate a positively identified legacy sensor. DomoticzEx
            # may expose an energy meter with a TypeName other than "kWh"
            # (or without TypeName); EnergyMeterMode is the persistent
            # discriminator. Treat an unknown type conservatively: retaining
            # the existing Unit is safer than creating another power device.
            is_known_legacy_sensor = (
                old_power is not None and old_type is not None and not is_kwh_meter
            )
            if is_known_legacy_sensor:
                # Domoticz does not safely convert a Custom sensor into a kWh
                # meter in place. Keep its history and reserve its Unit under
                # an archive alias; the new kWh meter receives a fresh Unit.
                assignments = domoticz.get_unit_assignments(parent_id)
                archive_alias = '_legacy_duplicate_power_' + str(power_unit)
                suffix = 1
                while archive_alias in assignments:
                    suffix += 1
                    archive_alias = (
                        '_legacy_duplicate_power_' + str(power_unit) + '_' + str(suffix)
                    )
                domoticz.migrate_unit_alias(parent_id, 'power', archive_alias)
            elif old_power is not None and not is_kwh_meter:
                domoticz.debug(
                    'Keeping existing power Unit ' + str(power_unit) + ' for '
                    + parent_id + ': DomoticzEx type is unknown; refusing duplicate migration.'
                )

        super().register()

    def convert_message(self, message):
        message = super().convert_message(message)
        raw = message.raw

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
