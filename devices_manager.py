import domoticz
from adapters import adapter_by_model
from zigbee_message import ZigbeeMessage
from adapter import UniversalAdapter


class DevicesManager:
    def __init__(self):
        self.devices = {}

    def set_devices(self, zigbee_devices):
        self.devices = {}

        for item in zigbee_devices:
            device_id = item['ieee_address']

            if item.get('type') == 'Coordinator':
                domoticz.debug('Coordinator address is ' + device_id)
                continue

            if 'definition' not in item:
                domoticz.error(item['friendly_name'] + ': device definition not found')
                continue

            model = item['definition'].get('model')
            if not model:
                domoticz.error(item['friendly_name'] + ': device model not found')
                continue

            if model in adapter_by_model:
                adapter = adapter_by_model[model](domoticz.get_devices())
                adapter.name = item['friendly_name']
                adapter.zigbee_device = item
                adapter.register()
                self.devices[device_id] = adapter
            else:
                self.devices[device_id] = UniversalAdapter(item)

    def get_device_by_id(self, ieee_addr):
        return self.devices.get(ieee_addr)

    def get_device_by_name(self, friendly_name):
        for adapter in self.devices.values():
            if adapter.zigbee_device.get('friendly_name') == friendly_name:
                return adapter
        return None

    def get_device_by_parent_id(self, parent_id):
        for adapter in self.devices.values():
            device_data = adapter._get_legacy_device_data()
            if device_data is not None and domoticz.get_parent_device_id(device_data) == parent_id:
                return adapter
        return None

    def handle_mqtt_message(self, device_name, message):
        adapter = self.get_device_by_name(device_name)
        if adapter is None:
            domoticz.debug(device_name + ': no adapter found to handle MQTT message from device')
            return

        adapter.handle_mqtt_message(ZigbeeMessage(message))

    def handle_command(self, parent_id, unit, command, level, color):
        adapter = self.get_device_by_parent_id(parent_id)
        if adapter is None:
            return None
        return adapter.handle_domoticz_command(parent_id, unit, command, level, color)

    def remove(self, friendly_name):
        adapter = self.get_device_by_name(friendly_name)
        if adapter is None:
            return
        adapter.remove()
