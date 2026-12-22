# DomoticzEx migration plan

## Safety rules

- This work stays on `feature/domoticzex-device-expansion`; `master` is not modified.
- The existing plugin installation and its Domoticz hardware instance must remain untouched during development.
- Do not delete, rename, or recreate existing Domoticz devices as part of an in-place upgrade.
- The first usable build must be installable as a separate plugin directory and a separate Domoticz hardware instance.
- The old plugin must remain available for immediate rollback. No migration of existing device records is allowed in the first test build.

## Findings from the current code

The current implementation uses the legacy flat plugin API:

- `domoticz.py:get_first_available_unit()` allocates hardware-global Units 1–253.
- `devices/device.py` creates one `Domoticz.Device(Unit=..., DeviceID=...)` per logical feature and resolves devices by scanning the flat `Devices` mapping.
- `plugin.py:onCommand()` uses the legacy callback signature and assumes `Devices[Unit]`.
- `api/api.py` reserves Unit 255 as an API transport device.
- `devices_manager.py` and the group manager decode commands by parsing the legacy DeviceID string.

DomoticzEx instead exposes a hierarchical collection: `Devices[DeviceID].Units[Unit]`. Logical widgets are created with `Domoticz.Unit(DeviceID=..., Unit=...).Create()`, and command callbacks include both DeviceID and Unit. The upstream Domoticz-Zigbee implementation demonstrates this model.

## Required implementation work

1. Introduce a DomoticzEx-specific device access layer. It must not silently fall back to the legacy flat API.
2. Use a stable parent DeviceID per Zigbee endpoint/device and allocate child Units within that parent. Persist the alias-to-Unit mapping so reordering exposes cannot change a widget's identity.
3. Convert all device classes to create/update/delete child Units and resolve them by parent DeviceID plus Unit.
4. Update universal and vendor-specific adapters, group handling, command dispatch, device removal, and MQTT bridge API handling.
5. Move the API transport from the legacy reserved Unit 255 to its own DomoticzEx DeviceID and Unit.
6. Add tests for allocation, persistence, duplicate prevention, restart recovery, command routing, removal, API transport, and more than 255 logical widgets across multiple Zigbee devices.
7. Add a separate-install test procedure and rollback instructions before declaring the branch test-ready.

## Important compatibility and migration constraints

- Existing legacy DeviceIDs are of the form `IEEE_ALIAS`. A DomoticzEx parent/child layout changes the storage identity to `DeviceID + Unit`; this cannot be treated as a transparent in-place update.
- The first test release must create a separate, clearly prefixed namespace for its DeviceIDs so it cannot collide with the legacy plugin or other Domoticz hardware.
- Do not run both implementations against the same DeviceID namespace.
- The test build is not ready until the installed DomoticzEx API signature is verified against the user's exact Domoticz stable build and all automated tests pass.

## Acceptance criteria

- More than 255 logical widgets can be created across the Zigbee network.
- No existing legacy widget is modified or deleted.
- Widget identity and alias-to-Unit assignment survive plugin restart and bridge device-list reordering.
- On/off, dimmer, selector, RGB/RGBW/CT, sensors, battery, link quality, groups, and API commands work.
- Removing one Zigbee device removes only its own test widgets.
- The old plugin can be restored by stopping the test hardware instance and re-enabling the old one; no database conversion is required.
