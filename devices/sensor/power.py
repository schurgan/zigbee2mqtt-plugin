import domoticz
from devices.device import Device


class PowerSensor(Device):
    def create_device(self, unit, device_id, device_name):
        return domoticz.create_unit(
            unit, device_id, device_name,
            TypeName="Custom",
            Options={"Custom": "1;W"}
        )

    def get_numeric_value(self, value, device):
        return 0

    def get_string_value(self, value, device):
        return str(round(float(value), 1))
