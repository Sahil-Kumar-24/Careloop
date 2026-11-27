"""Unit tests for per-device key authentication; no database access."""

import unittest

from backend.app.device_auth import generate_device_key, hash_device_key, verify_device_key


class DeviceKeyTests(unittest.TestCase):
    def test_generated_key_is_random_and_matches_its_hash(self):
        first = generate_device_key()
        second = generate_device_key()

        self.assertGreaterEqual(len(first), 40)
        self.assertNotEqual(first, second)
        self.assertTrue(verify_device_key(first, hash_device_key(first)))

    def test_wrong_missing_and_legacy_hashes_are_rejected(self):
        stored = hash_device_key("synthetic-test-device-key")

        self.assertFalse(verify_device_key("other-synthetic-key", stored))
        self.assertFalse(verify_device_key(None, stored))
        self.assertFalse(verify_device_key("synthetic-test-device-key", None))
        self.assertFalse(verify_device_key("synthetic-test-device-key", ""))
        self.assertFalse(verify_device_key("synthetic-test-device-key", "legacy-plain-key"))

    def test_oversized_key_is_rejected(self):
        self.assertFalse(verify_device_key("x" * 257, hash_device_key("valid-test-key")))


if __name__ == "__main__":
    unittest.main()
