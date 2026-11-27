#pragma once

// Copy this file to device_secrets.h and enter local values on your own machine.
// device_secrets.h is ignored by Git. Do not share it or include it in screenshots.
#define CARELOOP_WIFI_SSID "REPLACE_WITH_YOUR_HOTSPOT_NAME"
#define CARELOOP_WIFI_PASSWORD "REPLACE_WITH_YOUR_HOTSPOT_PASSWORD"
#define CARELOOP_DEVICE_ID "REPLACE_WITH_REGISTERED_DEVICE_ID"
#define CARELOOP_DEVICE_KEY "REPLACE_WITH_ONE_TIME_DEVICE_KEY"

// Replace the documentation-only address with the laptop's current hotspot IPv4.
#define CARELOOP_RAW_API_URL "http://192.0.2.1:8000/device/raw-readings"
