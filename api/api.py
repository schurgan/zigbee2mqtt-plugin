import DomoticzEx as Domoticz
import json
import domoticz
from api.commands import commands


class API:
    DEVICE_ID = "Z2MEX_API"
    UNIT = 1

    def __init__(self, devices, on_command):
        self.devices = devices
        self.execute_command = on_command
        self.parent_id = self.DEVICE_ID
        self.unit = self.UNIT
        self.requests = {}
        self._create_transport()

    def handle_request(self, request):
        try:
            data = json.loads(request)
        except (TypeError, ValueError) as exc:
            Domoticz.Error("Invalid Zigbee2MQTT API request: " + str(exc))
            return

        if not isinstance(data, dict) or data.get('type') != 'request':
            return

        request_id = data.get('requestId')
        command_name = data.get('command')
        params = data.get('params', {})
        Domoticz.Debug(
            'New request: [' + str(request_id) + '] ' + str(command_name)
            + '(' + json.dumps(params) + ')'
        )

        if command_name not in commands:
            self._send_response(request_id, True, 'unknown command')
            return

        command = commands[command_name](request_id, self._handle_api_command)
        self.requests[request_id] = command
        command.execute(params)

    def handle_mqtt_message(self, topic, message):
        for command in list(self.requests.values()):
            command.handle_mqtt_message(topic, message)

    def handle_device_modified(self, parent_id, unit):
        if parent_id != self.parent_id or unit != self.unit:
            return False
        transport = domoticz.get_unit(self.parent_id, self.unit)
        if transport is None:
            Domoticz.Error("Zigbee2MQTT API transport Unit is missing")
            return True
        self.handle_request(transport.sValue)
        return True

    def _handle_api_command(self, command, data):
        if command == 'send_response':
            return self._send_response(data['request_id'], False, data['payload'])
        if command == 'send_error':
            return self._send_response(data['request_id'], True, data['payload'])
        if command == 'send_update':
            return self._send_update(data['request_id'], data['payload'])
        return self.execute_command(command, data)

    def _create_transport(self):
        domoticz.create_transport_unit(
            self.parent_id,
            self.unit,
            'Zigbee2MQTT API Transport',
            TypeName='Text'
        )

    def _write_transport(self, response):
        transport = domoticz.get_unit(self.parent_id, self.unit)
        if transport is None:
            Domoticz.Error("Cannot write Zigbee2MQTT API response: transport Unit is missing")
            return
        domoticz.update_device(transport, {
            'nValue': 0,
            'sValue': response
        })

    def _send_response(self, request_id, is_error, payload):
        if request_id in self.requests:
            del self.requests[request_id]

        self._write_transport(json.dumps({
            'type': 'response',
            'requestId': request_id,
            'isError': is_error,
            'payload': payload
        }))

    def _send_update(self, request_id, payload):
        self._write_transport(json.dumps({
            'type': 'status',
            'requestId': request_id,
            'payload': payload
        }))
