"""DomoticzEx runtime access layer.

All Domoticz access in the migrated device model goes through this module.
There is deliberately no fallback to the legacy flat Devices/Device API.
"""

import DomoticzEx as Domoticz
import plugin

from domoticzex_identity import (
    allocate_unit,
    group_parent_device_id,
    parent_device_id,
    storage_key_for_parent,
)


def log(message):
    return Domoticz.Log(message)


def error(message):
    return Domoticz.Error(message)


def debug(message):
    return Domoticz.Debug(message)


def get_devices():
    return plugin.Devices


def get_parent_device_id(device_data):
    """Resolve the parent identity for a Zigbee endpoint or group."""
    if not isinstance(device_data, dict):
        raise ValueError("device_data must be a dictionary")
    if device_data.get("type") == "Group":
        return group_parent_device_id(device_data.get("friendly_name"))
    return parent_device_id(device_data.get("ieee_addr"))


def get_group_parent_device_id(group_name):
    return group_parent_device_id(group_name)


def _configuration():
    config = Domoticz.Configuration()
    if config is None:
        return {}
    if not isinstance(config, dict):
        raise RuntimeError("DomoticzEx.Configuration() did not return a dictionary")
    return config


def get_unit_assignments(parent_id):
    """Read and validate the persistent alias-to-Unit map for a parent."""
    key = storage_key_for_parent(parent_id)
    value = _configuration().get(key, {})
    if not isinstance(value, dict):
        raise RuntimeError("Stored DomoticzEx Unit map is not a dictionary: " + parent_id)

    validated = {}
    used = set()
    for alias, unit in value.items():
        if not isinstance(alias, str) or not alias:
            raise RuntimeError("Invalid alias in stored DomoticzEx Unit map: " + repr(alias))
        if not isinstance(unit, int) or isinstance(unit, bool) or not 1 <= unit <= 254:
            raise RuntimeError("Invalid Unit in stored DomoticzEx Unit map: " + repr(unit))
        if unit in used:
            raise RuntimeError("Duplicate Unit in stored DomoticzEx Unit map: " + str(unit))
        used.add(unit)
        validated[alias] = unit
    return validated


def save_unit_assignments(parent_id, assignments):
    """Persist a validated alias-to-Unit map through DomoticzEx Configuration."""
    key = storage_key_for_parent(parent_id)
    snapshot = dict(assignments)
    used = set()
    for alias, unit in snapshot.items():
        if not isinstance(alias, str) or not alias:
            raise ValueError("invalid alias in Unit map: " + repr(alias))
        if not isinstance(unit, int) or isinstance(unit, bool) or not 1 <= unit <= 254:
            raise ValueError("invalid Unit in Unit map: " + repr(unit))
        if unit in used:
            raise ValueError("duplicate Unit in Unit map: " + str(unit))
        used.add(unit)

    config = _configuration()
    config[key] = snapshot
    Domoticz.Configuration(config)
    persisted = _configuration().get(key)
    if persisted != snapshot:
        raise RuntimeError(
            "DomoticzEx did not persist the Unit assignment map for " + parent_id
        )


def reserve_unit(parent_id, alias):
    """Return a stable Unit for alias, persisting new assignments before creation."""
    assignments = get_unit_assignments(parent_id)
    existing_parent = get_devices()
    if existing_parent is not None and parent_id in existing_parent:
        parent_units = getattr(existing_parent[parent_id], "Units", {})
        mapped_units = set(assignments.values())
        unmanaged_units = set(parent_units.keys()) - mapped_units
        if unmanaged_units:
            raise RuntimeError(
                "parent contains Units without Zigbee2MQTTEx assignments: "
                + ", ".join(str(item) for item in sorted(unmanaged_units))
            )

    previous = assignments.get(alias)
    unit = allocate_unit(alias, assignments)
    if previous is None:
        save_unit_assignments(parent_id, assignments)
    return unit


def get_unit_for_alias(parent_id, alias):
    return get_unit_assignments(parent_id).get(alias)


def _unit_collection_entry(units, unit):
    """Resolve a Unit regardless of whether DomoticzEx keys Units by int or str."""
    if units is None:
        return None, None

    for key in (unit, str(unit)):
        try:
            if key in units:
                return key, units[key]
        except (TypeError, KeyError):
            pass

    try:
        entries = units.items()
    except AttributeError:
        entries = ()

    for key, candidate in entries:
        candidate_unit = getattr(candidate, "Unit", None)
        if candidate_unit == unit or str(candidate_unit) == str(unit):
            return key, candidate
    return None, None


def get_unit(parent_id, unit):
    devices = get_devices()
    if devices is None or parent_id not in devices:
        return None
    parent = devices[parent_id]
    units = getattr(parent, "Units", None)
    _, device = _unit_collection_entry(units, unit)
    return device


def get_existing_unit(parent_id, unit):
    return get_unit(parent_id, unit)


def _refresh_parent(parent_id):
    """Refresh a cached DomoticzEx parent and its Units from the database."""
    devices = get_devices()
    if devices is None or parent_id not in devices:
        return False

    parent = devices[parent_id]
    refresh = getattr(parent, "Refresh", None)
    if not callable(refresh):
        debug("DomoticzEx parent " + parent_id + " has no Refresh() method")
        return False

    refresh()
    return True


def create_unit(unit, parent_id, name, **device_options):
    """Create one DomoticzEx child Unit, refreshing stale cached Units first."""
    if not isinstance(unit, int) or isinstance(unit, bool) or not 1 <= unit <= 254:
        raise ValueError("DomoticzEx Unit must be an integer in the range 1..254")
    if not isinstance(parent_id, str) or not parent_id.startswith("Z2MEX_"):
        raise ValueError("Refusing to create a Unit outside the Z2MEX namespace")
    if not name:
        raise ValueError("DomoticzEx Unit name must not be empty")

    existing = get_unit(parent_id, unit)
    if existing is not None:
        return existing

    # Domoticz may already have the Unit in its database while the Python
    # Devices[parent].Units cache is stale. Refresh before attempting Create().
    _refresh_parent(parent_id)
    existing = get_unit(parent_id, unit)
    if existing is not None:
        debug(
            "Reusing refreshed DomoticzEx Unit "
            + parent_id + "/" + str(unit) + " (" + name + ")"
        )
        return existing

    parent = get_devices().get(parent_id) if get_devices() is not None else None
    cached_units = getattr(parent, "Units", {}) if parent is not None else {}
    debug(
        "Creating DomoticzEx Unit "
        + parent_id + "/" + str(unit)
        + "; cached Unit keys before Create: "
        + repr(list(cached_units.keys()))
    )

    Domoticz.Unit(
        DeviceID=parent_id,
        Unit=unit,
        Name=name,
        **device_options
    ).Create()

    created = get_unit(parent_id, unit)
    if created is None:
        # Some framework builds update the database before the cached parent.
        _refresh_parent(parent_id)
        created = get_unit(parent_id, unit)

    if created is None:
        parent = get_devices().get(parent_id) if get_devices() is not None else None
        cached_units = getattr(parent, "Units", {}) if parent is not None else {}
        raise RuntimeError(
            "DomoticzEx did not expose created Unit "
            + parent_id + "/" + str(unit)
            + "; cached Unit keys after Create/Refresh: "
            + repr(list(cached_units.keys()))
        )
    return created


def create_transport_unit(parent_id, unit, name, **device_options):
    """Create or reuse a dedicated transport Unit in the isolated namespace."""
    existing = get_unit(parent_id, unit)
    if existing is not None:
        return existing
    return create_unit(unit, parent_id, name, **device_options)


def update_device(device, values, log=True):
    """Update an existing DomoticzEx Unit; optionally suppress history logging."""
    if device is None:
        raise ValueError("Cannot update a missing DomoticzEx Unit")
    for key, value in values.items():
        setattr(device, key, value)
    device.Update(Log=log, UpdateProperties=True, UpdateOptions=('Options' in values))


def delete_unit(parent_id, unit):
    """Delete only the specified child Unit; never delete a parent implicitly."""
    devices = get_devices()
    if devices is None or parent_id not in devices:
        return False

    parent = devices[parent_id]
    units = getattr(parent, "Units", None)
    key, device = _unit_collection_entry(units, unit)
    if device is None:
        return False

    device.Delete()
    if key is not None:
        try:
            units.pop(key, None)
        except AttributeError:
            pass
    return True


def delete_unit_alias(parent_id, alias):
    """Delete only one plugin-owned Unit and its alias assignment."""
    assignments = get_unit_assignments(parent_id)
    unit = assignments.get(alias)
    if unit is None:
        return False

    delete_unit(parent_id, unit)
    if get_unit(parent_id, unit) is not None:
        raise RuntimeError(
            "DomoticzEx did not delete obsolete Unit " + parent_id + "/" + str(unit)
        )

    del assignments[alias]
    save_unit_assignments(parent_id, assignments)
    return True


def get_plugin_config(key=None):
    config = {
        "trackLinkQuality": False if plugin.Parameters["Mode4"] == 'No' else True,
        "useBatteryDevices": False if plugin.Parameters["Mode5"] == 'No' else True,
        "blackList": plugin.Parameters["Mode2"]
    }
    return config[key] if key in config else config
