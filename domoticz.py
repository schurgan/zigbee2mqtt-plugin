"""DomoticzEx runtime access layer."""
import DomoticzEx as Domoticz
import plugin
from domoticzex_identity import allocate_unit, group_parent_device_id, parent_device_id, storage_key_for_parent


def log(message): return Domoticz.Log(message)
def error(message): return Domoticz.Error(message)
def debug(message): return Domoticz.Debug(message)
def get_devices(): return plugin.Devices


def get_parent_device_id(device_data):
    if not isinstance(device_data, dict): raise ValueError("device_data must be a dictionary")
    if device_data.get("type") == "Group": return group_parent_device_id(device_data.get("friendly_name"))
    return parent_device_id(device_data.get("ieee_addr"))


def get_group_parent_device_id(group_name): return group_parent_device_id(group_name)


def _configuration():
    config = Domoticz.Configuration()
    if config is None: return {}
    if not isinstance(config, dict): raise RuntimeError("DomoticzEx.Configuration() did not return a dictionary")
    return config


def get_unit_assignments(parent_id):
    value = _configuration().get(storage_key_for_parent(parent_id), {})
    if not isinstance(value, dict): raise RuntimeError("Stored DomoticzEx Unit map is not a dictionary: " + parent_id)
    validated, used = {}, set()
    for alias, unit in value.items():
        if not isinstance(alias, str) or not alias: raise RuntimeError("Invalid alias in stored DomoticzEx Unit map: " + repr(alias))
        if not isinstance(unit, int) or isinstance(unit, bool) or not 1 <= unit <= 254: raise RuntimeError("Invalid Unit in stored DomoticzEx Unit map: " + repr(unit))
        if unit in used: raise RuntimeError("Duplicate Unit in stored DomoticzEx Unit map: " + str(unit))
        used.add(unit)
        validated[alias] = unit
    return validated


def save_unit_assignments(parent_id, assignments):
    snapshot, used = dict(assignments), set()
    for alias, unit in snapshot.items():
        if not isinstance(alias, str) or not alias: raise ValueError("invalid alias in Unit map: " + repr(alias))
        if not isinstance(unit, int) or isinstance(unit, bool) or not 1 <= unit <= 254: raise ValueError("invalid Unit in Unit map: " + repr(unit))
        if unit in used: raise ValueError("duplicate Unit in Unit map: " + str(unit))
        used.add(unit)
    config = _configuration()
    config[storage_key_for_parent(parent_id)] = snapshot
    Domoticz.Configuration(config)
    if _configuration().get(storage_key_for_parent(parent_id)) != snapshot:
        raise RuntimeError("DomoticzEx did not persist the Unit assignment map for " + parent_id)


def migrate_unit_alias(parent_id, old_alias, new_alias):
    """Move a legacy alias without changing Unit identity; never guess on conflicts."""
    key = storage_key_for_parent(parent_id)
    config = _configuration()
    raw = config.get(key, {})
    if not isinstance(raw, dict): raise RuntimeError("Stored DomoticzEx Unit map is not a dictionary: " + parent_id)
    assignments = dict(raw)
    old_unit, new_unit = assignments.get(old_alias), assignments.get(new_alias)
    if old_unit is None: return "missing"
    for alias, unit in assignments.items():
        if not isinstance(alias, str) or not alias: raise RuntimeError("Invalid alias in stored DomoticzEx Unit map: " + repr(alias))
        if not isinstance(unit, int) or isinstance(unit, bool) or not 1 <= unit <= 254: raise RuntimeError("Invalid Unit in stored DomoticzEx Unit map: " + repr(unit))
    if new_unit is not None:
        if new_unit == old_unit:
            del assignments[old_alias]
            config[key] = assignments
            Domoticz.Configuration(config)
            if _configuration().get(key) != assignments: raise RuntimeError("Could not persist merged alias map for " + parent_id)
            return "merged"

        # The legacy alias is the pre-migration identity. Keep its Unit as the
        # active identity and archive the newly allocated alias instead of
        # switching the adapter to a history-less duplicate.
        archived_alias = "_legacy_duplicate_" + new_alias + "_" + str(new_unit)
        suffix = 1
        while archived_alias in assignments:
            suffix += 1
            archived_alias = "_legacy_duplicate_" + new_alias + "_" + str(new_unit) + "_" + str(suffix)
        assignments[archived_alias] = new_unit
        assignments[new_alias] = old_unit
        del assignments[old_alias]
        save_unit_assignments(parent_id, assignments)
        return "preserved_legacy"
    assignments[new_alias] = old_unit
    del assignments[old_alias]
    save_unit_assignments(parent_id, assignments)
    return "migrated"


def reserve_unit(parent_id, alias):
    assignments = get_unit_assignments(parent_id)
    devices = get_devices()
    if devices is not None and parent_id in devices:
        parent_units = getattr(devices[parent_id], "Units", {})
        unmanaged = set(parent_units.keys()) - set(assignments.values())
        if unmanaged: raise RuntimeError("parent contains Units without Zigbee2MQTTEx assignments: " + ", ".join(str(x) for x in sorted(unmanaged)))
    previous = assignments.get(alias)
    unit = allocate_unit(alias, assignments)
    if previous is None: save_unit_assignments(parent_id, assignments)
    return unit


def get_unit_for_alias(parent_id, alias): return get_unit_assignments(parent_id).get(alias)


def _unit_collection_entry(units, unit):
    if units is None: return None, None
    for key in (unit, str(unit)):
        try:
            if key in units: return key, units[key]
        except (TypeError, KeyError): pass
    try: entries = units.items()
    except AttributeError: entries = ()
    for key, candidate in entries:
        value = getattr(candidate, "Unit", None)
        if value == unit or str(value) == str(unit): return key, candidate
    return None, None


def get_unit(parent_id, unit):
    devices = get_devices()
    if devices is None or parent_id not in devices: return None
    _, device = _unit_collection_entry(getattr(devices[parent_id], "Units", None), unit)
    return device


def get_existing_unit(parent_id, unit): return get_unit(parent_id, unit)


def _refresh_parent(parent_id):
    devices = get_devices()
    if devices is None or parent_id not in devices: return False
    refresh = getattr(devices[parent_id], "Refresh", None)
    if not callable(refresh):
        debug("DomoticzEx parent " + parent_id + " has no Refresh() method")
        return False
    refresh()
    return True


def create_unit(unit, parent_id, name, **device_options):
    if not isinstance(unit, int) or isinstance(unit, bool) or not 1 <= unit <= 254: raise ValueError("DomoticzEx Unit must be an integer in the range 1..254")
    if not isinstance(parent_id, str) or not parent_id.startswith("Z2MEX_"): raise ValueError("Refusing to create a Unit outside the Z2MEX namespace")
    if not name: raise ValueError("DomoticzEx Unit name must not be empty")
    existing = get_unit(parent_id, unit)
    if existing is not None: return existing
    _refresh_parent(parent_id)
    existing = get_unit(parent_id, unit)
    if existing is not None: return existing
    parent = get_devices().get(parent_id) if get_devices() is not None else None
    cached = getattr(parent, "Units", {}) if parent is not None else {}
    debug("Creating DomoticzEx Unit " + parent_id + "/" + str(unit) + "; cached Unit keys before Create: " + repr(list(cached.keys())))
    Domoticz.Unit(DeviceID=parent_id, Unit=unit, Name=name, **device_options).Create()
    created = get_unit(parent_id, unit)
    if created is None:
        _refresh_parent(parent_id)
        created = get_unit(parent_id, unit)
    if created is None:
        parent = get_devices().get(parent_id) if get_devices() is not None else None
        cached = getattr(parent, "Units", {}) if parent is not None else {}
        raise RuntimeError("DomoticzEx did not expose created Unit " + parent_id + "/" + str(unit) + "; cached Unit keys after Create/Refresh: " + repr(list(cached.keys())))
    return created


def create_transport_unit(parent_id, unit, name, **device_options):
    existing = get_unit(parent_id, unit)
    return existing if existing is not None else create_unit(unit, parent_id, name, **device_options)


def update_device(device, values, log=True):
    if device is None: raise ValueError("Cannot update a missing DomoticzEx Unit")
    for key, value in values.items(): setattr(device, key, value)
    device.Update(Log=log, UpdateProperties=True, UpdateOptions=('Options' in values))


def delete_unit(parent_id, unit):
    devices = get_devices()
    if devices is None or parent_id not in devices: return False
    units = getattr(devices[parent_id], "Units", None)
    key, device = _unit_collection_entry(units, unit)
    if device is None: return False
    device.Delete()
    if key is not None:
        try: units.pop(key, None)
        except AttributeError: pass
    return True


def delete_unit_alias(parent_id, alias):
    assignments = get_unit_assignments(parent_id)
    unit = assignments.get(alias)
    if unit is None: return False
    delete_unit(parent_id, unit)
    if get_unit(parent_id, unit) is not None: raise RuntimeError("DomoticzEx did not delete obsolete Unit " + parent_id + "/" + str(unit))
    del assignments[alias]
    save_unit_assignments(parent_id, assignments)
    return True


def get_plugin_config(key=None):
    config = {"trackLinkQuality": False if plugin.Parameters["Mode4"] == 'No' else True, "useBatteryDevices": False if plugin.Parameters["Mode5"] == 'No' else True, "blackList": plugin.Parameters["Mode2"]}
    return config[key] if key in config else config
