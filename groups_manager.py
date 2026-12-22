import domoticz
from zigbee_message import ZigbeeMessage
from adapters.on_off_switch_adapter import OnOffSwitchAdapter
from adapters.dimmable_bulb_adapter import DimmableBulbAdapter
from adapters.dimmable_ct_bulb_adapter import DimmableCtBulbAdapter
from adapters.rgb_adapter import RGBAdapter
from adapters.rgbw_adapter import RGBWAdapter


class GroupsManager:
    def __init__(self):
        self.groups = {}

    def register_groups(self, groups):
        previous_groups = self.groups
        current_groups = {}

        for item in groups:
            group_name = item['friendly_name']
            group_id = group_name
            device_data = {
                'type': 'Group',
                'definition': {'model': 'Group'},
                'ieee_address': group_id,
                'friendly_name': group_name
            }

            domoticz.log('Group ' + group_name)
            if group_name in previous_groups:
                current_groups[group_name] = previous_groups[group_name]
                continue

            adapter = self._get_adapter(group_name)
            adapter.name = group_name
            adapter.zigbee_device = device_data
            adapter.register()
            current_groups[group_name] = adapter

        # Remove only groups no longer reported by the Zigbee2MQTT bridge.
        for group_name, old_adapter in previous_groups.items():
            if group_name not in current_groups:
                old_adapter.remove()

        self.groups = current_groups

    def _get_adapter(self, group_name):
        domoticz_devices = domoticz.get_devices()
        if group_name.endswith('_dimmer'):
            adapter = DimmableBulbAdapter(domoticz_devices)
        elif group_name.endswith('_ct'):
            adapter = DimmableCtBulbAdapter(domoticz_devices)
        elif group_name.endswith('_rgb'):
            adapter = RGBAdapter(domoticz_devices)
        elif group_name.endswith('_rgbw'):
            adapter = RGBWAdapter(domoticz_devices)
        else:
            adapter = OnOffSwitchAdapter(domoticz_devices)

        # Groups do not publish link quality; remove the optional helper widget.
        if domoticz.get_plugin_config('trackLinkQuality') and adapter.devices:
            adapter.devices.pop(0)
        return adapter

    def _get_group_by_id(self, group_id):
        return self.groups.get(group_id)

    def get_group_by_parent_id(self, parent_id):
        for adapter in self.groups.values():
            device_data = adapter._get_legacy_device_data()
            if device_data is not None and domoticz.get_parent_device_id(device_data) == parent_id:
                return adapter
        return None

    def get_group_by_name(self, friendly_name):
        return self._get_group_by_id(friendly_name)

    def handle_mqtt_message(self, group_name, message):
        adapter = self.get_group_by_name(group_name)
        if adapter is None:
            domoticz.debug('Group "' + group_name + '" not found')
            return None
        adapter.handle_mqtt_message(ZigbeeMessage(message))

    def handle_command(self, parent_id, unit, command, level, color):
        adapter = self.get_group_by_parent_id(parent_id)
        if adapter is None:
            return None
        return adapter.handle_domoticz_command(parent_id, unit, command, level, color)

    def remove(self, group_name):
        adapter = self.groups.get(group_name)
        if adapter is None:
            return
        adapter.remove()
        self.groups.pop(group_name, None)

    def _get_group_address_by_name(self, friendly_name):
        # Keep the complete name as the in-memory key; parent IDs are hashed separately.
        return friendly_name
