# Zigbee2MQTTEx – DomoticzEx migration test branch

This branch contains an isolated test port of the Zigbee2MQTT plugin to the DomoticzEx Python API.

> **TEST BRANCH – DO NOT UPGRADE YOUR EXISTING INSTALLATION.**
>
> Keep the current `Zigbee2MQTT` plugin directory and hardware instance unchanged. Install this branch into a second plugin directory and add a separate `Zigbee2MQTTEx` hardware instance. The migration is still a draft until it has been tested on the target Domoticz stable build.

## Separate installation

1. Change to the Domoticz plugins directory:
   ```bash
   cd domoticz/plugins
   ```
2. Clone this branch into a new directory. Do not clone over the existing plugin:
   ```bash
   git clone --single-branch --branch feature/domoticzex-device-expansion https://github.com/schurgan/zigbee2mqtt-plugin.git zigbee2mqtt_ex
   ```
3. Restart Domoticz.
4. Keep the existing Zigbee2MQTT hardware instance enabled. Add a second hardware instance with type **Zigbee2MQTTEx**.
5. Configure the test instance for the same MQTT broker and Zigbee2MQTT base topic. Use a distinct MQTT Client ID if you enter one manually.
6. Confirm that the new instance creates only `Z2MEX_` parent IDs and does not change any existing legacy widgets.

The test plugin uses its own DomoticzEx DeviceID namespace, API transport and custom page files. Its page is installed separately as `zigbee2mqtt_ex.html`.

## Rollback

1. Stop or disable only the `Zigbee2MQTTEx` hardware instance.
2. Keep or re-enable the existing `Zigbee2MQTT` hardware instance.
3. Do not remove or modify the legacy plugin directory.
4. The test plugin removes only its own custom page files on stop. Test Units remain in Domoticz under the isolated `Z2MEX_` namespace and can be removed separately after validation.

## Current status

- The feature branch includes the DomoticzEx parent/Unit runtime, persistent Unit mapping, device and group routing, API transport and a separate custom page.
- GitHub Actions currently checks Python compilation and automated unit tests.
- Automated tests use a fake DomoticzEx runtime. They do not replace a live test on the exact Domoticz stable build.

See [DOMOTICZEX_MIGRATION_PLAN.md](DOMOTICZEX_MIGRATION_PLAN.md) for the architecture, test procedure and remaining release gates.

## Zigbee group suffixes

The plugin determines the default Domoticz group widget from the Zigbee group name:

| Suffix | Device type |
|---|---|
| `_dimmer` | Dimmer switch |
| `_ct` | Dimmer with color temperature |
| `_rgb` | RGB switch |
| `_rgbw` | RGBW switch |

Without a recognized suffix, an On/Off switch is created.

## Supported Zigbee devices

See [SUPPORTED_DEVICES.md](SUPPORTED_DEVICES.md).
