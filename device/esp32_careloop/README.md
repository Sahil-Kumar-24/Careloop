# ESP32 raw PPG and motion prototype

This firmware collects actual MAX30102 IR/RED samples and MPU6050 raw
acceleration. The optical sensor is configured for 100 conversions/second with
four-sample FIFO averaging, producing an effective stream of 25 samples/second.
It analyzes non-overlapping 100-sample (four-second) windows with the bundled
MAXREFDES117-derived routine and posts each window to
`POST /device/ppg-windows`. The existing `POST /device/raw-readings` endpoint
continues to accept older single-sample firmware payloads.

Pulse and SpO2 outputs are experimental algorithm estimates, not medical
measurements. They are omitted when the example IR contact heuristic indicates
no finger, when raw accelerometer axis range suggests motion, or when the
algorithm/range checks reject an output. The contact and motion cutoffs are
prototype engineering heuristics, not clinical thresholds. MPU6050 data is
used only as a coarse motion gate; no motion compensation is claimed. The
firmware retains the full 100-sample window for its calculation and sends it to
the server, which stores a 26-point real waveform preview per window to limit
database growth. It sends one database window row per four seconds, rather than
one row per optical sample.

The algorithm originates in SparkFun's Example8_SPO2 based on Maxim's
MAXREFDES117 example. It expects 25 Hz and a 100-point window. Its ratio-to-SpO2
lookup table is approximate and has no calibration for this individual sensor,
breakout, finger placement, or LED current. Invalid flags and broad output
sanity checks are honored, but neither output is clinically validated.

## Local configuration

1. Copy `device_secrets.example.h` to `device_secrets.h` in this folder.
2. Fill in the hotspot SSID/password, registered device ID, one-time device key,
   and the laptop's current hotspot IPv4 in `CARELOOP_RAW_API_URL`.
3. Keep `device_secrets.h` local. `.gitignore` excludes it.
4. Install/select the ESP32 Arduino board support and the SparkFun MAX3010x and
   U8g2 libraries in Arduino IDE. The sketch uses the existing I2C pins GPIO 21
   (SDA) and GPIO 22 (SCL); it does not change wiring.
5. Start the backend bound to the laptop hotspot IPv4, not only `127.0.0.1`, so
   the ESP32 can reach it. Keep the MySQL connection guard enabled; the guard
   restricts the backend's database connection and does not control HTTP bind
   exposure.

The window JSON contains the registered `device_id`, start/end epoch times,
sample rate, algorithm identifier, optional experimental outputs, and 100
objects containing raw IR/RED and acceleration axes. `X-Device-Key` is sent in
the request header. The server checks the device credential, timestamp, window
duration, contact heuristic, motion ranges, and output bounds. Values are stored
in the raw telemetry table; they do not enter clinical sensor-reading tables
or run sensor flag triggers. Authorized patient/staff raw-reading APIs return
these additional fields subject to their existing access rules.

The installed SparkFun library's bundled Maxim algorithm/license notice must
remain available when redistributing the firmware. See the library's
`LICENSE.md` and the source notices. This is prototype telemetry over local
plain HTTP, not a clinical device. Use a trusted local hotspot only. The new
firmware has only been compile-checked; it has not been uploaded to or
physically retested on the ESP32. Uploading it is required before the new PPG
window endpoint and dashboard estimates can receive data.
