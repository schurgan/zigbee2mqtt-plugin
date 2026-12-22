import json
import DomoticzEx as Domoticz
import domoticz
from devices.base_colortemp_light import BaseRGBWLight


class RGBWLight(BaseRGBWLight):
    def create_device(self, unit, device_id, device_name):
        return domoticz.create_unit(unit, device_id, device_name, Type=241, Subtype=4, Switchtype=7)
