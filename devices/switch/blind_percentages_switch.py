import DomoticzEx as Domoticz
import domoticz
from devices.device import Device


class BlindSwitch(Device):
    def create_device(self, unit, device_id, device_name):
        return domoticz.create_unit(unit, device_id, device_name, Type=244, Subtype=73, Switchtype=13)

    def get_numeric_value(self, value, device):
        if (value==100):
            return 0
        elif (value==0):
            return 1
        else:
            return 2

    def get_string_value(self, value, device):
        return str(int(100-value))
        
