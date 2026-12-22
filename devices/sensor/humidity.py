import DomoticzEx as Domoticz
import domoticz
from devices.device import Device


class HumiditySensor(Device):
    def create_device(self, unit, device_id, device_name):
        return domoticz.create_unit(unit, device_id, device_name, TypeName="Humidity")

    def get_numeric_value(self, value, device):
        return int(value)

    def get_string_value(self, value, device):
        return '0'
