import unittest
from pathlib import Path

from backend.app.main import PpgWindowIn


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SKETCH_PATH = PROJECT_ROOT / "device" / "esp32_careloop" / "esp32_careloop.ino"


class Esp32FirmwareContractTests(unittest.TestCase):
    def test_sketch_window_payload_matches_backend_model(self):
        sketch = SKETCH_PATH.read_text(encoding="utf-8-sig")
        for field in PpgWindowIn.model_fields:
            quoted_json_key = chr(92) + '"' + field + chr(92) + '"'
            self.assertIn(quoted_json_key, sketch)
        for field in PpgWindowIn.model_fields:
            if field == "samples":
                self.assertIn("for (size_t i = 0; i < BUFFER_SIZE; ++i)", sketch)
            else:
                self.assertIn(field, sketch)
        self.assertIn("MAXREFDES117_MAXIM_25HZ_100", sketch)
        self.assertIn("maxim_heart_rate_and_oxygen_saturation", sketch)

    def test_sketch_posts_batched_windows_using_device_key_header(self):
        sketch = SKETCH_PATH.read_text(encoding="utf-8-sig")

        self.assertIn('url += "/device/ppg-windows"', sketch)
        self.assertIn('http.addHeader("X-Device-Key", CARELOOP_DEVICE_KEY)', sketch)
        self.assertIn("http.POST(body)", sketch)
        self.assertNotIn('"/device/readings"', sketch)

    def test_sketch_labels_estimates_as_experimental_and_preserves_raw_values(self):
        sketch = SKETCH_PATH.read_text(encoding="utf-8-sig")

        self.assertIn("experimental estimates only, not medical measurements", sketch)
        self.assertIn("RAW IR=", sketch)
        self.assertIn("X-Device-Key", sketch)
        self.assertIn("NO FINGER", sketch)
        self.assertIn("MOTION", sketch)
        self.assertIn("SIGNAL POOR", sketch)
        self.assertIn("BPM VALID", sketch)
        self.assertIn("SpO2 ESTIMATE", sketch)
        self.assertIn("ACQUIRING", sketch)

    def test_sampling_window_matches_bundled_algorithm_contract(self):
        sketch = SKETCH_PATH.read_text(encoding="utf-8-sig")

        self.assertIn("constexpr uint32_t kPpgSampleIntervalMs = 1000 / FreqS", sketch)
        self.assertIn("opticalSensor.setup(kPpgLedAmplitude, 4, 2, 100, 411, 4096)", sketch)
        self.assertIn("setPulseAmplitudeIR(kPpgLedAmplitude)", sketch)
        self.assertIn("setPulseAmplitudeRed(kPpgLedAmplitude)", sketch)
        self.assertIn("BUFFER_SIZE];", sketch)
        self.assertIn("readMax30102FifoSample", sketch)
        self.assertIn("kMax30102FifoCapacity = 32", sketch)
        self.assertIn("sample.sampledAtMillis", sketch)
        self.assertNotIn("kMaximumSampleGapMs", sketch)
        self.assertIn("WINDOW_COMPLETE n=%u", sketch)
        self.assertIn("algorithm=%s pulse=%ld(valid=%d) spo2=%ld(valid=%d)", sketch)
        self.assertIn("WINDOW_RESET reason=%s", sketch)
        self.assertIn("last_window=%s | fresh=%s", sketch)


if __name__ == "__main__":
    unittest.main()
