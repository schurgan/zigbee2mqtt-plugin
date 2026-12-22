import DomoticzEx as Domoticz
import domoticz
from devices.device import Device


class OnOffSwitch(Device):
    def __init__(self, devices, alias, value_key, device_name_suffix=''):
        super().__init__(devices, alias, value_key, device_name_suffix)
        self.icon = 1

    def set_icon(self, icon_number):
        self.icon = icon_number

    def create_device(self, unit, device_id, device_name):
        return domoticz.create_unit(unit, device_id, device_name, TypeName="Switch", Image=self.icon)

    def get_numeric_value(self, value, device):
        if (value.lower() == 'on'):
            return 1
        elif (value.lower() == 'off'):
            return 0
        else:
            return device.nValue

    def get_string_value(self, value, device):
        n_value = self.get_numeric_value(value, device)
        return 'On' if n_value == 1 else 'Off'

    def update_device(self, device, values, log=True):
        # A switch notification must represent a real state transition.
        # Battery/link-quality changes alone must not emit a Domoticz Update,
        # because event-based notifications may react to every Update call.
        state_changed = (
            values.get('nValue', device.nValue) != device.nValue
            or values.get('sValue', device.sValue) != device.sValue
        )
        if state_changed:
            super().update_device(device, values, log=True)

    def handle_command(self, device_data, command, level, color):
        device = self.get_device(device_data['ieee_addr'], self.alias)
        if device is None:
            Domoticz.Error(
                'Command "' + command + '" received for missing switch "' + self.alias + '"'
            )
            return

        Domoticz.Debug(
            'Command "' + command + '" sent for device "' + device.Name
            + '"; waiting for MQTT state confirmation'
        )
        # Do not update Domoticz optimistically. The displayed state is changed
        # only when Zigbee2MQTT publishes the resulting device state.
