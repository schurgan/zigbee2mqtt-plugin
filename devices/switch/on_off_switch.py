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

    def update_device(self, device, values):
        # Keep metadata updates (battery and signal quality) even when the
        # switch state itself has not changed.
        if any(
            getattr(device, key, None) != new_value
            for key, new_value in values.items()
        ):
            super().update_device(device, values)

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
