import domoticz
import blacklist


class Device:
    MAX_ALIAS_LENGTH = 6

    def __init__(self, devices, alias, value_key, device_name_suffix=''):
        # The old constructor argument is retained to avoid changing every
        # adapter constructor; DomoticzEx access is always resolved by parent ID.
        self.devices = devices
        self.alias = alias
        self.value_key = value_key
        self.device_name_suffix = device_name_suffix
        self.check_values_on_update = True
        self.parent_device_id = None
        self.device_data = None

        if len(self.alias) > self.MAX_ALIAS_LENGTH:
            raise ValueError('Alias "' + self.alias + '" is too long to generate valid DeviceID')

    def _set_device_context(self, device_data):
        self.device_data = device_data
        self.parent_device_id = domoticz.get_parent_device_id(device_data)

    def get_device(self, address=None, alias=None):
        """Resolve this logical widget through Devices[parent].Units[unit]."""
        if alias is not None and alias != self.alias:
            return None
        if self.parent_device_id is None:
            if self.device_data is None:
                return None
            self._set_device_context(self.device_data)

        unit = domoticz.get_unit_for_alias(self.parent_device_id, self.alias)
        if unit is None:
            return None
        return domoticz.get_unit(self.parent_device_id, unit)

    def _create_device(self, device_data):
        self._set_device_context(device_data)
        device_address = device_data['ieee_addr']
        legacy_device_id = device_address + '_' + self.alias

        domoticz.debug(
            'Creating DomoticzEx Unit to handle "' + self.value_key +
            '" key for device with address ' + device_address
        )

        if blacklist.has(legacy_device_id):
            domoticz.debug('Device is in blacklist, skipped.')
            return None

        try:
            unit = domoticz.reserve_unit(self.parent_device_id, self.alias)
        except (RuntimeError, ValueError) as exc:
            domoticz.error(
                'Can not allocate DomoticzEx Unit for "' + legacy_device_id + '": ' + str(exc)
            )
            return None

        device_name = device_data['friendly_name'] + self.device_name_suffix
        try:
            return self.create_device(unit, self.parent_device_id, device_name)
        except Exception as exc:
            domoticz.error(
                'Unable to create DomoticzEx Unit for "' + device_name + '": ' + repr(exc)
            )
            return None

    def create_device(self, unit, parent_device_id, device_name):
        domoticz.error(
            'Unable to create device to handle "' + self.value_key +
            '" value for device "' + device_name + '"'
        )

    def disable_value_check_on_update(self):
        self.check_values_on_update = False

    def update_device(self, device, values, log=True):
        domoticz.update_device(device, values, log=log)

    def register(self, device_data):
        self._set_device_context(device_data)
        device = self.get_device()
        if device is None:
            self._create_device(device_data)

    def remove(self, device_data=None):
        if isinstance(device_data, dict):
            self._set_device_context(device_data)
        device = self.get_device()
        if device is not None:
            unit = domoticz.get_unit_for_alias(self.parent_device_id, self.alias)
            domoticz.delete_unit(self.parent_device_id, unit)

    def get_message_value(self, message):
        return message.raw.get(self.value_key)

    def get_numeric_value(self, value, device):
        domoticz.error(
            'Device with alias "' + self.alias + '" for key ' +
            self.value_key + ' can not calculate numeric value'
        )

    def get_string_value(self, value, device):
        domoticz.error(
            'Device with alias "' + self.alias + '" for key ' +
            self.value_key + ' can not calculate string value'
        )

    def get_device_args(self, value, device, message):
        return {
            'nValue': self.get_numeric_value(value, device),
            'sValue': self.get_string_value(value, device)
        }

    def handle_message(self, device_data, message):
        self._set_device_context(device_data)
        device = self.get_device()
        value = self.get_message_value(message)

        if device is None:
            # Create only; the update is retried on the next MQTT state message.
            return self._create_device(device_data)

        # Battery and link quality are independent of the primary measurement.
        # Some MQTT payloads contain only metadata; do not discard those updates.
        battery_level = message.get_battery_level()
        signal_level = message.get_signal_level()
        device_values = {}
        if battery_level is not None:
            device_values['BatteryLevel'] = battery_level
        if signal_level is not None:
            device_values['SignalLevel'] = signal_level

        if value is not None:
            device_values.update(self.get_device_args(value, device, message))
        elif not device_values:
            domoticz.debug('Received unchanged heartbeat message from device "' + device.Name + '"')
            return None

        # Every field except battery/link quality is part of the primary
        # device state (including Level, Color, Options, energy, power, etc.).
        metadata_keys = ('BatteryLevel', 'SignalLevel')
        primary_values = {
            key: current for key, current in device_values.items()
            if key not in metadata_keys
        }
        metadata_values = {
            key: current for key, current in device_values.items()
            if key in metadata_keys
        }
        primary_changed = any(
            getattr(device, key, None) != current
            for key, current in primary_values.items()
        )
        metadata_changed = any(
            getattr(device, key, None) != current
            for key, current in metadata_values.items()
        )

        if primary_changed or metadata_changed:
            self.update_device(device, device_values, log=primary_changed)

    def handle_command(self, device_data, command, level, color):
        self._set_device_context(device_data)
        device = self.get_device()
        if device is None:
            domoticz.error(
                'Command "' + command + '" received for missing DomoticzEx Unit '
                + str(self.parent_device_id) + '/' + self.alias
            )
            return None

        domoticz.debug('Command "' + command + '" from device "' + device.Name + '"')
