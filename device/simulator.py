"""Loopback-only simulator for raw, explicitly synthetic device telemetry."""

from __future__ import annotations

import argparse
import getpass
import os
import random
import re
import time
from urllib.parse import urlsplit

import requests


API_URL = "http://127.0.0.1:8000/device/raw-readings"
HEALTH_URL = "http://127.0.0.1:8000/health"
EXPECTED_DATABASE = "careloop_repair_test"
SIMULATOR_DEVICE_PATTERN = re.compile(r"^CL-SIM-[A-Za-z0-9._:-]{1,52}$")
_ALLOWED_HOST = "127.0.0.1"
_ALLOWED_PORT = 8000
_ALLOWED_PATH = "/device/raw-readings"


def validate_device_id(device_id: str) -> None:
    if not isinstance(device_id, str) or not SIMULATOR_DEVICE_PATTERN.fullmatch(device_id):
        raise ValueError("Use a synthetic device ID beginning CL-SIM- (maximum 60 characters).")


def validate_api_url(api_url: str = API_URL) -> None:
    try:
        parsed = urlsplit(api_url)
        port = parsed.port
    except ValueError:
        raise ValueError("The simulator API URL is invalid.") from None
    if (
        parsed.scheme != "http"
        or parsed.hostname != _ALLOWED_HOST
        or port != _ALLOWED_PORT
        or parsed.path != _ALLOWED_PATH
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
    ):
        raise ValueError("The simulator can post only to the local CareLoop raw-reading endpoint.")


def make_raw_payload(
    device_id: str,
    measured_at_ms: int | None = None,
    rng: random.Random | None = None,
) -> dict[str, int | str]:
    validate_device_id(device_id)
    random_source = rng or random
    timestamp = measured_at_ms if measured_at_ms is not None else int(time.time() * 1000)
    if not isinstance(timestamp, int) or timestamp <= 0:
        raise ValueError("The sample timestamp must be a positive epoch-millisecond integer.")
    return {
        "device_id": device_id,
        "measured_at_ms": timestamp,
        "ir_count": random_source.randint(25_000, 250_000),
        "red_count": random_source.randint(10_000, 200_000),
        "accel_x_raw": random_source.randint(-32_768, 32_767),
        "accel_y_raw": random_source.randint(-32_768, 32_767),
        "accel_z_raw": random_source.randint(-32_768, 32_767),
    }


def verify_backend_target(session) -> None:
    response = session.get(HEALTH_URL, timeout=5)
    response.raise_for_status()
    health = response.json()
    if health.get("status") != "healthy" or health.get("database") != EXPECTED_DATABASE:
        raise ValueError("The local backend is not healthy on the isolated CareLoop test database.")


def send_raw_payload(session, payload: dict[str, int | str], device_key: str, api_url: str = API_URL):
    validate_api_url(api_url)
    validate_device_id(str(payload.get("device_id", "")))
    if not isinstance(device_key, str) or not device_key.strip():
        raise ValueError("A registered simulator device key is required.")
    verify_backend_target(session)
    return session.post(
        api_url,
        json=payload,
        headers={"X-Device-Key": device_key},
        timeout=5,
    )


def _interval_seconds(value: str) -> int:
    try:
        interval = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("interval must be an integer from 1 to 60") from None
    if not 1 <= interval <= 60:
        raise argparse.ArgumentTypeError("interval must be an integer from 1 to 60")
    return interval


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Send synthetic raw sensor counts to the local CareLoop test backend. No BPM or SpO2 is generated."
    )
    parser.add_argument("--device-id", required=True, help="Registered synthetic device ID beginning CL-SIM-")
    parser.add_argument("--continuous", action="store_true", help="Continue sending synthetic raw samples")
    parser.add_argument("--interval", type=_interval_seconds, default=2, help="Seconds between samples (1-60)")
    args = parser.parse_args()

    try:
        validate_device_id(args.device_id)
        validate_api_url()
    except ValueError as exc:
        parser.error(str(exc))

    device_key = os.environ.get("CARELOOP_SIM_DEVICE_KEY") or getpass.getpass(
        "Registered simulator device key (input hidden): "
    )
    if not device_key:
        parser.error("A registered simulator device key is required.")

    print("SIMULATED RAW SENSOR DATA ONLY — no BPM, SpO2, or fall determination.")
    print(f"Local API: {API_URL}")
    print(f"Synthetic device: {args.device_id}")
    sample_number = 0

    while True:
        sample_number += 1
        payload = make_raw_payload(args.device_id)
        try:
            response = send_raw_payload(requests, payload, device_key)
        except requests.exceptions.RequestException:
            print(f"Synthetic sample {sample_number}: request failed; response details suppressed.")
            return 1
        except ValueError as exc:
            print(f"Simulator stopped: {exc}")
            return 2

        if response.status_code not in {200, 201}:
            print(f"Synthetic sample {sample_number}: server rejected request (HTTP {response.status_code}).")
            return 1

        response_status = ""
        try:
            body = response.json()
            status = body.get("status")
            if status in {"stored", "duplicate_ignored"}:
                response_status = f" ({status})"
        except (ValueError, AttributeError):
            pass
        print(
            f"Synthetic raw sample {sample_number}: HTTP {response.status_code}{response_status}; "
            f"IR={payload['ir_count']} RED={payload['red_count']} "
            f"AX={payload['accel_x_raw']} AY={payload['accel_y_raw']} AZ={payload['accel_z_raw']}"
        )

        if not args.continuous:
            return 0
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
