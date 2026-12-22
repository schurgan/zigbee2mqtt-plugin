import domoticz
from adapters import adapter_by_model
from adapters.generic.plug import PlugAdapter
from zigbee_message import ZigbeeMessage
from adapter import UniversalAdapter


def _iter_exposed_features(exposes):
    """Yield named Zigbee2MQTT features, including nested switch/climate features."""
    for item in exposes or []:
        if not isinstance(item, dict):
            continue
        yield item
        yield from _iter_exposed_features(item.get('features', []))


def _is_writable_state(feature):
    if feature.get('name') != 'state':
        return False
    access = feature.get('access', 0)
    return bool(access & 1) and bool(access & 2)


def is_generic_plug(zigbee_device):
    """Identify unlisted smart plugs by their exposed writable state and plug features."""
    definition = zigbee_device.get('definition') or {}
    features = list(_iter_exposed_features(definition.get('exposes', [])))
    has_writable_state = any(_is_writable_state(feature) for feature in features)
    if not has_writable_state:
        return False

    names = {feature.get('name') for feature in features}
    # power_outage_memory is a strong plug indicator even on sockets without metering.
    return bool(names.intersection({
        'power_outage_memory', 'power', 'voltage', 'current'
    }))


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
                    old_adapter.remove()
                elif old_data.get('friendly_name') == item.get('friendly_name'):
                    current_devices[device_id] = old_adapter
                    continue

            # Apply the generic plug profile before model-specific fallbacks so
            # newly purchased/unlisted plug models get the same restricted units.
            adapter_type = PlugAdapter if is_generic_plug(item) else adapter_by_model.get(model)

            if adapter_type is not None:
                adapter = adapter_type(domoticz.get_devices())
                adapter.name = item['friendly_name']
                adapter.zigbee_device = item
                adapter.register()
                current_devices[device_id] = adapter
            else:
                current_devices[device_id] = UniversalAdapter(item)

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
            del self.devices[device_id]
            return
