"""
DomoticzEx identity and unit allocation primitives.

This module deliberately contains no calls to the Domoticz runtime.  It provides
stable, deterministic identities for the compatibility layer and can therefore
be tested outside Domoticz.
"""

import hashlib
import re


NAMESPACE = "Z2MEX"


def parent_device_id(ieee_address):
    """Return a namespaced DomoticzEx parent ID for a Zigbee IEEE address."""
    if not isinstance(ieee_address, str) or not ieee_address.strip():
        raise ValueError("ieee_address must be a non-empty string")
    normalized = ieeeee = ieee_address.strip().lower()
    if not re.fullmatch(r"0x[0-9a-f]{16}", normalized):
        raise ValueError("invalid Zigbee IEEE address: " + repr(ieee_address))
    return NAMESPACE + "_" + ieeeee[2:]


def normalize_alias(alias):
    """Normalize an existing logical-device alias without changing its meaning."""
    if not isinstance(alias, str) or not alias:
        raise ValueError("alias must be a non-empty string")
    # Keep the original alias as the persistent key; only reject separators
    # that would make legacy DeviceID parsing ambiguous.
    if "_" in alias:
        raise ValueError("alias must not contain underscore")
    return alias


def allocate_unit(alias, assignments):
    """
    Return a stable unit number for alias.

    assignments maps logical aliases to unit numbers. Existing assignments are
    never renumbered. New aliases receive the lowest free unit in 1..254.
    """
    alias = normalize_alias(alias)
    if alias in assignments:
        unit = assignments[alias]
        if not isinstance(unit, int) or isinstance(unit, bool) or not 1 <= unit <= 254:
            raise ValueError("stored unit for alias is invalid")
        return unit

    used = set()
    for key, value in assignments.items():
        normalize_alias(key)
        if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 254:
            raise ValueError("stored unit assignment is invalid")
        if value in used:
            raise ValueError("duplicate stored unit assignment")
        used.add(value)

    for unit in range(1, 255):
        if unit not in used:
            assignments[alias] = unit
            return unit
    raise RuntimeError("no free DomoticzEx unit available (1..254)")


def storage_key(ieee_address):
    """Return the configuration key used for one Zigbee parent."""
    return "zigbee2mqtt.domoticzex.units." + parent_device_id(ieee_address)


def legacy_device_id(ieee_address, alias):
    """Return the old logical DeviceID used by the current adapters."""
    return ieee_address + "_" + normalize_alias(alias)


def stable_alias_token(alias):
    """Short diagnostic token; never use this token as the persistent identity."""
    return hashlib.sha256(normalize_alias(alias).encode("utf-8")).hexdigest()[:10]
