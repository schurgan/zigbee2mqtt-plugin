from decimal import Decimal
import DomoticzEx as Domoticz
import domoticz
from devices.device import Device


class TemperatureSensor(Device):
    def create_device(self, unit, device_id, device_name):
        return domoticz.create_unit(unit, device_id, device_name, TypeName="Temperature")

    def get_numeric_value(self, value, device):
        return 0

    def get_string_value(self, value, device):
        return str(round(Decimal(value), 1))
