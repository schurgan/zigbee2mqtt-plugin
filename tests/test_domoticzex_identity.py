import unittest

from domoticzex_identity import (
    allocate_unit,
    group_parent_device_id,
    legacy_device_id,
    parent_device_id,
    storage_key,
)


class DomoticzExIdentityTests(unittest.TestCase):
    def test_parent_id_is_namespaced_and_normalized(self):
        self.assertEqual(
            parent_device_id("0x00124b001234abcd"),
            "Z2MEX_00124b001234abcd",
        )
        self.assertEqual(
            parent_device_id("0X00124B001234ABCD"),
            "Z2MEX_00124b001234abcd",
        )

    def test_invalid_ieee_address_is_rejected(self):
        for value in ("", "bridge", "0x1234", None):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parent_device_id(value)

    def test_unit_assignment_is_stable(self):
        assignments = {"state": 1, "battery": 2}
        self.assertEqual(allocate_unit("state", assignments), 1)
        self.assertEqual(allocate_unit("signal", assignments), 3)
        self.assertEqual(allocate_unit("signal", assignments), 3)
        self.assertEqual(assignments, {"state": 1, "battery": 2, "signal": 3})

    def test_reuses_lowest_free_unit(self):
        assignments = {"state": 1, "battery": 3}
        self.assertEqual(allocate_unit("temperature", assignments), 2)

    def test_rejects_duplicate_or_invalid_persisted_assignments(self):
        with self.assertRaises(ValueError):
            allocate_unit("new", {"state": 1, "battery": 1})
        with self.assertRaises(ValueError):
            allocate_unit("new", {"state": 255})
        with self.assertRaises(ValueError):
            allocate_unit("state", {"state": 1, "battery": 1})

    def test_capacity_is_254_units(self):
        assignments = {"a" + str(i): i for i in range(1, 255)}
        with self.assertRaises(RuntimeError):
            allocate_unit("last", assignments)

    def test_legacy_identity_is_preserved(self):
        self.assertEqual(
            legacy_device_id("0x00124b001234abcd", "state"),
            "0x00124b001234abcd_state",
        )

    def test_storage_key_is_parent_scoped(self):
        self.assertEqual(
            storage_key("0x00124b001234abcd"),
            "zigbee2mqtt.domoticzex.units.Z2MEX_00124b001234abcd",
        )

    def test_alias_with_underscore_is_preserved(self):
        assignments = {}
        self.assertEqual(allocate_unit("endpoint_state", assignments), 1)
        self.assertEqual(assignments, {"endpoint_state": 1})

    def test_group_parent_ids_are_stable_and_collision_resistant(self):
        first = group_parent_device_id("long_group_name_living")
        same = group_parent_device_id("long_group_name_living")
        second = group_parent_device_id("long_group_name_kitchen")

        self.assertEqual(first, same)
        self.assertNotEqual(first, second)
        self.assertTrue(first.startswith("Z2MEX_GROUP_"))


if __name__ == "__main__":
    unittest.main()
