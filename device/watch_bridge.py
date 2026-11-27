"""Deprecated legacy BPM bridge, intentionally disabled.

This old watch protocol supplies derived heart-rate values, not raw ESP32
sensor counts. It must not write those values into CareLoop clinical readings.
Use device/esp32_careloop/esp32_careloop.ino for raw hardware telemetry, or
device/simulator.py for explicitly synthetic raw-count testing.
"""


def main() -> int:
    print(
        "This legacy bridge is disabled because its input is derived BPM data. "
        "No serial port or CareLoop API connection was opened."
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())