import contextlib
import io
import random
import unittest
from unittest.mock import Mock, patch

from device import simulator
from device import watch_bridge


class RawDeviceSimulatorTests(unittest.TestCase):
    def test_payload_contains_raw_fields_only_and_is_bounded(self):
        payload = simulator.make_raw_payload(
            "CL-SIM-UNIT-01",
            measured_at_ms=1_800_000_000_000,
            rng=random.Random(7),
        )

        self.assertEqual(
            set(payload),
            {
                "device_id",
                "measured_at_ms",
                "ir_count",
                "red_count",
                "accel_x_raw",
                "accel_y_raw",
                "accel_z_raw",
            },
        )
        self.assertNotIn("measurement_type", payload)
        self.assertNotIn("value", payload)
        self.assertNotIn("quality", payload)
        self.assertGreaterEqual(payload["ir_count"], 0)
        self.assertLessEqual(payload["ir_count"], 4_294_967_295)
        for field in ("accel_x_raw", "accel_y_raw", "accel_z_raw"):
            self.assertGreaterEqual(payload[field], -32_768)
            self.assertLessEqual(payload[field], 32_767)

    def test_simulator_rejects_non_synthetic_device_ids(self):
        for device_id in ("ESP32-REAL-01", "DEV-ESP32-001", "", "CL-SIM-"):
            with self.subTest(device_id=device_id):
                with self.assertRaises(ValueError):
                    simulator.validate_device_id(device_id)

    def test_simulator_only_allows_exact_loopback_endpoint(self):
        simulator.validate_api_url()
        for api_url in (
            "http://localhost:8000/device/raw-readings",
            "http://127.0.0.1:3306/device/raw-readings",
            "https://127.0.0.1:8000/device/raw-readings",
            "http://192.0.2.1:8000/device/raw-readings",
            "http://127.0.0.1:8000/device/readings",
        ):
            with self.subTest(api_url=api_url):
                with self.assertRaises(ValueError):
                    simulator.validate_api_url(api_url)

    def test_send_uses_raw_endpoint_and_device_key_header(self):
        session = Mock()
        session.get.return_value.json.return_value = {
            "status": "healthy",
            "database": "careloop_repair_test",
        }
        payload = simulator.make_raw_payload("CL-SIM-UNIT-02", measured_at_ms=1_800_000_000_000)
        device_key = "temporary-test-value"

        simulator.send_raw_payload(session, payload, device_key)

        session.get.assert_called_once_with(simulator.HEALTH_URL, timeout=5)
        session.post.assert_called_once_with(
            simulator.API_URL,
            json=payload,
            headers={"X-Device-Key": device_key},
            timeout=5,
        )

    def test_send_rejects_empty_device_key_before_network(self):
        session = Mock()
        payload = simulator.make_raw_payload("CL-SIM-UNIT-03", measured_at_ms=1_800_000_000_000)

        with self.assertRaises(ValueError):
            simulator.send_raw_payload(session, payload, "")

        session.get.assert_not_called()
        session.post.assert_not_called()

    def test_send_refuses_write_when_health_target_does_not_match(self):
        session = Mock()
        session.get.return_value.json.return_value = {
            "status": "healthy",
            "database": "careloop",
        }
        payload = simulator.make_raw_payload("CL-SIM-UNIT-04", measured_at_ms=1_800_000_000_000)

        with self.assertRaises(ValueError):
            simulator.send_raw_payload(session, payload, "temporary-test-value")

        session.post.assert_not_called()

    def test_main_uses_environment_key_for_one_raw_sample_without_prompting(self):
        session = Mock()
        session.get.return_value.json.return_value = {
            "status": "healthy",
            "database": "careloop_repair_test",
        }
        session.post.return_value.status_code = 201
        session.post.return_value.json.return_value = {"status": "stored"}
        key = "protected-test-key"
        output = io.StringIO()

        with (
            patch("sys.argv", ["simulator.py", "--device-id", "CL-SIM-UNIT-05"]),
            patch.dict(simulator.os.environ, {"CARELOOP_SIM_DEVICE_KEY": key}),
            patch.object(simulator, "requests", session),
            patch.object(simulator.getpass, "getpass") as hidden_prompt,
            contextlib.redirect_stdout(output),
        ):
            result = simulator.main()

        self.assertEqual(result, 0)
        hidden_prompt.assert_not_called()
        session.get.assert_called_once_with(simulator.HEALTH_URL, timeout=5)
        session.post.assert_called_once()
        posted = session.post.call_args.kwargs
        self.assertEqual(posted["headers"], {"X-Device-Key": key})
        self.assertEqual(
            set(posted["json"]),
            {
                "device_id",
                "measured_at_ms",
                "ir_count",
                "red_count",
                "accel_x_raw",
                "accel_y_raw",
                "accel_z_raw",
            },
        )
        self.assertNotIn(key, output.getvalue())

    def test_legacy_bpm_bridge_is_disabled_without_opening_connections(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = watch_bridge.main()

        self.assertEqual(result, 2)
        self.assertIn("disabled", output.getvalue())
        self.assertIn("No serial port or CareLoop API connection was opened", output.getvalue())


if __name__ == "__main__":
    unittest.main()
