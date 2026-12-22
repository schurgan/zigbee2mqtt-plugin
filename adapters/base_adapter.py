import domoticz
from devices.custom_sensor import CustomSensor


class Adapter:
    def __init__(self, domoticz_devices):
        self.devices = []

        if domoticz.get_plugin_config('trackLinkQuality'):
            self.devices.append(CustomSensor(domoticz_devices, 'signal', 'linkquality', ' (Link Quality)'))

    def convert_message(self, message):
        return message

    def _get_legacy_device_data(self):
        if 'type' not in self.zigbee_device:
            domoticz.error(self.name + ': device does not contain type')
            return None

        if 'definition' not in self.zigbee_device or 'model' not in self.zigbee_device['definition']:
            domoticz.error(self.name + ': device definition does not contain model')
            return None

        return {
            'type': self.zigbee_device['type'],
            'definition': self.zigbee_device['definition'],
            'model': self.zigbee_device['definition']['model'],
            'ieee_addr': self.zigbee_device['ieee_address'],
            'friendly_name': self.name
        }

    def register(self):
        device_data = self._get_legacy_device_data()
        if device_data is None:
            return
        for device in self.devices:
            device.register(device_data)

    def remove(self, device_data=None):
        device_data = device_data or self._get_legacy_device_data()
        for device in self.devices:
            device.remove(device_data)

    def get_device_by_alias(self, alias):
        for device in self.devices:
            if device.alias == alias:
                return device
        return None

    def get_device_by_unit(self, parent_id, unit):
        """Resolve a callback's parent/Unit pair to the adapter's logical device."""
        for device in self.devices:
            if device.parent_device_id != parent_id:
                continue
            assigned_unit = domoticz.get_unit_for_alias(parent_id, device.alias)
            if assigned_unit == unit:
                unit_obj = domoticz.get_unit(parent_id, unit)
                if unit_obj is not None:
                    return device.alias, unit_obj
        return None, None

    def handle_domoticz_command(self, parent_id, unit, command, level, color):
        alias, unit_obj = self.get_device_by_unit(parent_id, unit)
        if alias is None:
            domoticz.error(
                'No logical device mapped to DomoticzEx callback '
                + str(parent_id) + '/' + str(unit)
            )
            return None
        return self.handle_command(alias, unit_obj, command, level, color)

    def update_link_quality(self, device_data, message):
        config = domoticz.get_plugin_config()
        if config["trackLinkQuality"] is False:
            return None

        if 'linkquality' in message.raw:
            device = self.get_device_by_alias('signal')
            if device is not None:
                device.handle_message(device_data, message)

    def handle_mqtt_message(self, message):
        converted_message = self.convert_message(message)
        device_data = self._get_legacy_device_data()

        if device_data is None:
            domoticz.debug(self.name + ': not enough details to handle MQTT message from device')
            return

        for device in self.devices:
            device.handle_message(device_data, converted_message)

    def handle_command(self, alias, device, command, level, color):
        domoticz.debug('Update command has not been implemented for device "' + device.Name + '"')
