# DomoticzEx migration plan

## Safety rules

- All migration work remains on `feature/domoticzex-device-expansion`; `master` is unchanged.
- The existing plugin directory and its Domoticz hardware instance must remain untouched.
- The test build uses the isolated `Z2MEX_` parent namespace and a separate `Zigbee2MQTTEx` hardware key.
- Existing legacy DeviceIDs and widgets are never migrated, renamed, deleted, or recreated.
- The first test install must use a separate plugin directory and a separate Domoticz hardware instance.
- Rollback is by stopping/disabling the test hardware instance and re-enabling the legacy hardware instance. Test Units remain isolated under `Z2MEX_` and can be removed separately after validation.

## Architecture findings

The original implementation used the legacy flat plugin API:

- `domoticz.py:get_first_available_unit()` allocated hardware-global Units 1–253.
- `devices/device.py` created one `Domoticz.Device(Unit=..., DeviceID=...)` per logical feature and searched the flat `Devices` map.
- `plugin.py:onCommand()` used the legacy callback signature and assumed `Devices[Unit]`.
- `api/api.py` reserved Unit 255 as an API transport device.
- Device and group command dispatch parsed the legacy `IEEE_ALIAS` DeviceID string.

DomoticzEx exposes a hierarchical collection: `Devices[DeviceID].Units[Unit]`. Logical widgets are created with `Domoticz.Unit(DeviceID=..., Unit=...).Create()`, and command callbacks carry both DeviceID and Unit. The upstream Domoticz-Zigbee implementation was used to verify these contracts, including the Unit update and delete lifecycle.

## Implemented on the feature branch

- Added `domoticzex_identity.py` for namespaced IEEE/group parent IDs, alias validation, stable Unit allocation (1–254 per parent), and parent-scoped configuration keys.
- Added the Ex-only runtime layer in `domoticz.py`: persistent alias-to-Unit mappings, fail-closed validation of corrupt maps and unmanaged Units, child Unit create/update/delete, and post-create verification.
- Refactored the base device class and widget creators to use parent DeviceID plus child Unit. The per-device Unit map survives plugin restarts and bridge device-list reordering.
- Refactored adapter dispatch, device manager, group manager, and plugin callbacks to use the DomoticzEx `(DeviceID, Unit)` signatures. Explicit device/group removal deletes only the matching test Units and removes the adapter from active routing so late MQTT messages cannot recreate deleted widgets.
- Moved the API transport from legacy Unit 255 to `Z2MEX_API/1`.
- Namespaced the test plugin metadata, custom page, frontend assets, and uninstall cleanup so the test plugin does not overwrite or remove the legacy plugin page.
- Kept a separate persistent Unit assignment for each device or group. Deleting a child widget removes only that child from DomoticzEx's in-memory Units collection; its assignment is retained so it can be recreated with the same Unit.

## Automated checks

- `tests/test_domoticzex_identity.py` covers ID generation, alias preservation, stable allocation, invalid/duplicate maps, capacity, and compatibility identity.
- `tests/test_domoticzex_runtime.py` uses a fake DomoticzEx runtime to cover persistent per-parent allocation, Unit creation/update/deletion/recreation, API transport, protection against unmanaged Units, and 260 logical widgets spread across 130 parent IDs, and fail-closed behavior when a configuration write is not persisted.
- `.github/workflows/domoticzex.yml` compiles the Python sources and runs unittest discovery on branch pushes and pull requests.
- The current draft PR check passed on the latest tested branch revision: Python compilation succeeded and all 16 tests passed (GitHub Actions run `51011263922`).

## Separate-install test procedure

1. Clone or check out this branch into a new plugin directory. Do not replace the legacy plugin directory.
2. Add a second Domoticz hardware instance using the `Zigbee2MQTTEx` plugin. Keep the existing Zigbee2MQTT hardware instance enabled.
3. Configure the test instance for the same MQTT broker and Zigbee2MQTT base topic. Use a distinct MQTT Client ID if one is configured manually.
4. Confirm in the Domoticz log that the new hardware starts, receives the bridge device list, and creates only `Z2MEX_` parents and child Units.
5. Exercise a small selection of devices first: on/off, dimmer, one sensor, a group, and the API page. Check command routing and restart persistence before broad use.
6. Confirm that the legacy hardware instance and its widgets remain unchanged.

## Rollback

1. Stop or disable only the `Zigbee2MQTTEx` hardware instance.
2. Re-enable the existing legacy Zigbee2MQTT hardware instance if needed.
3. Do not uninstall or modify the legacy plugin directory.
4. The test plugin's `onStop` removes only its own `zigbee2mqtt_ex` frontend files. Domoticz test Units remain under the isolated `Z2MEX_` namespace and can be removed separately after confirming they are no longer needed.

## Remaining release gates

- Current branch head must pass the new GitHub Actions workflow.
- DomoticzEx signatures and behavior must be exercised on the user's exact Domoticz stable build; a fake runtime cannot prove host-level compatibility.
- Confirm that the custom page is discovered and the API transport can be selected in the live Domoticz UI.
- Complete a limited live test before declaring the branch production-ready.
