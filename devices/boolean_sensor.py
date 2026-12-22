import DomoticzEx as Domoticz
import domoticz
from devices.device import Device


class BooleanSensor(Device):
    SENSOR_TYPE_CONTACT = 2
    SENSOR_TYPE_SMOKE = 5
    SENSOR_TYPE_MOTION = 8
    SENSOR_TYPE_DOOR_CONTACT = 11

    def __init__(self, devices, alias, value_key, sensor_type, device_name_suffix = ''):
        super().__init__(devices, alias, value_key, device_name_suffix)
        self.sensor_type = sensor_type

    def create_device(self, unit, device_id, device_name):
        if (self.sensor_type == None):
            Domoticz.Error('Sensor type is not specified')
            return

        return domoticz.create_unit(unit, device_id, device_name, Type=244, Subtype=73, Switchtype=self.sensor_type)

    def update_device(self, device, values):	
        if values['nValue'] != device.nValue or values['sValue'] != device.sValue:	
            super().update_device(device, values)	

    def get_numeric_value(self, value, device):
        return 1 if value else 0

    def get_string_value(self, value, device):
        return str(self.get_numeric_value(value, device))
