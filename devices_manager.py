import domoticz
from adapters import adapter_by_model
from zigbee_message import ZigbeeMessage
from adapter import UniversalAdapter


class DevicesManager:
    def __init__(self):
        self.devices = {}

    def set_devices(self, zigbee_devices):
        previous_devices = self.devices
        current_devices = {}

        for item in zigbee_devices:
            device_id = item.get('ieee_address')
            if not device_id:
                domoticz.error('Skipping Zigbee device without ieee_address')
                continue

            if item.get('type') == 'Coordinator':
                domoticz.debug('Coordinator address is ' + device_id)
                continue

            if 'definition' not in item:
                domoticz.error(item.get('friendly_name', device_id) + ': device definition not found')
                # Keep the previous adapter while the bridge reports an incomplete interview.
                if device_id in previous_devices:
                    current_devices[device_id] = previous_devices[device_id]
                continue

            model = item['definition'].get('model')
            if not model:
                domoticz.error(item.get('friendly_name', device_id) + ': device model not found')
                if device_id in previous_devices:
                    current_devices[device_id] = previous_devices[device_id]
                continue

            old_adapter = previous_devices.get(device_id)
            if old_adapter is not None:
                old_data = old_adapter.zigbee_device
                old_definition = old_data.get('definition', {})
                if (
                    old_definition.get('model') != model
                    or old_definition.get('exposes') != item['definition'].get('exposes')
                ):
                    # Rebuild widgets only if the device's feature definition changed.
                    old_adapter.remove()
                elif old_data.get('friendly_name') == item.get('friendly_name'):
                    # Keep the existing adapter and its widget objects for an unchanged device.
                    current_devices[device_id] = old_adapter
                    continue

            if model in adapter_by_model:
                adapter = adapter_by_model[model](domoticz.get_devices())
                adapter.name = item['friendly_name']
                adapter.zigbee_device = item
                adapter.register()
                current_devices[device_id] = adapter
            else:
                current_devices[device_id] = UniversalAdapter(item)

        # Keep Domoticz widgets for devices removed outside this plugin or when
        # the user chose not to remove them in the API dialog. Explicit removal
        # is handled by remove(); stale adapters are simply no longer commandable.
        self.devices = current_devices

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
        for device_id, adapter in list(self.devices.items()):
            if adapter.zigbee_device.get('friendly_name') != friendly_name:
                continue
            adapter.remove()
            # Prevent late retained MQTT state from recreating deleted widgets.
            del self.devices[device_id]
            return
