import DomoticzEx as Domoticz
import domoticz
from devices.light.rgb import RGBLight

class RGBWLight(RGBLight):
    def create_device(self, unit, device_id, device_name):
        return domoticz.create_unit(unit, device_id, device_name, Type=241, Subtype=4, Switchtype=7)