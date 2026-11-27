/*
 * CareLoop ESP32 raw PPG and motion prototype.
 *
 * The MAX30102 produces a 25 sample/second effective stream by sampling at
 * 100 SPS and averaging four FIFO conversions. A separate high-priority task
 * drains the FIFO while the Arduino loop performs Wi-Fi requests and OLED
 * updates. Every complete 100-sample (four-second) window is passed to the
 * bundled MAXREFDES117-derived routine. Any resulting pulse/SpO2 values are
 * experimental estimates only, not medical measurements.
 *
 * Keep device_secrets.h local. Do not print the configured Wi-Fi or device key.
 */

#include <HTTPClient.h>
#include <WiFi.h>
#include <Wire.h>
#include <sys/time.h>
#include <time.h>
#include <U8g2lib.h>
#include "MAX30105.h"
#include "spo2_algorithm.h"
#include "device_secrets.h"

#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/semphr.h>
#include <freertos/task.h>

namespace {
constexpr uint8_t kMpuAddress = 0x68;
constexpr uint8_t kMpuPowerRegister = 0x6B;
constexpr uint8_t kMpuAccelConfigRegister = 0x1C;
constexpr uint8_t kMpuAccelOutputRegister = 0x3B;
constexpr uint8_t kMax30102OverflowRegister = 0x05;
constexpr uint8_t kMax30102FifoDataRegister = 0x07;
constexpr uint8_t kMax30102FifoCapacity = 32;
constexpr uint8_t kPpgLedAmplitude = 0x3F;  // 12.6 mA per LED per the SparkFun library scale.
constexpr uint32_t kPpgSampleIntervalMs = 1000 / FreqS;
constexpr uint32_t kWifiRetryIntervalMs = 10000;
constexpr uint32_t kDisplayRefreshIntervalMs = 1000;
constexpr uint32_t kEstimateFreshnessMs = 6000;
constexpr uint32_t kOverflowPollIntervalMs = 200;
constexpr size_t kDiagnosticMessageLength = 192;
constexpr uint32_t kMinimumPpgRateTenthsHz = 225;  // MAXIM algorithm assumes 25 Hz; accept measured 22.5–27.5 Hz.
constexpr uint32_t kMaximumPpgRateTenthsHz = 275;
constexpr uint32_t kContactIrThreshold = 50000;  // SparkFun example heuristic; not clinical.
constexpr uint16_t kMotionRangeThresholdRaw = 1600;  // About 0.1 g at the configured +/-2 g range.
constexpr char kPpgAlgorithmId[] = "MAXREFDES117_MAXIM_25HZ_100";

struct PpgSample {
  uint32_t ir;
  uint32_t red;
  int16_t accelX;
  int16_t accelY;
  int16_t accelZ;
  uint32_t sampledAtMillis;
};

struct PpgWindow {
  PpgSample samples[BUFFER_SIZE];
  uint64_t windowStartMs;
  uint64_t measuredAtMs;
  int32_t experimentalPulseBpm;
  int32_t experimentalSpo2;
  bool pulseValid;
  bool spo2Valid;
  bool timestampValid;
};

struct FirmwareDiagnostic {
  char message[kDiagnosticMessageLength];
};

MAX30105 opticalSensor;
U8G2_SSD1306_128X64_NONAME_F_HW_I2C display(U8G2_R0, U8X8_PIN_NONE);
QueueHandle_t ppgWindowQueue = nullptr;
QueueHandle_t diagnosticQueue = nullptr;
SemaphoreHandle_t i2cMutex = nullptr;
portMUX_TYPE sensorStateMux = portMUX_INITIALIZER_UNLOCKED;
volatile bool opticalSensorReady = false;
volatile bool motionSensorReady = false;
volatile uint32_t irCount = 0;
volatile uint32_t redCount = 0;
volatile int16_t accelXRaw = 0;
volatile int16_t accelYRaw = 0;
volatile int16_t accelZRaw = 0;
volatile bool latestWindowHasPulse = false;
volatile bool latestWindowHasSpo2 = false;
volatile int32_t latestPulseBpm = 0;
volatile int32_t latestSpo2 = 0;
volatile uint32_t latestWindowAtMillis = 0;
volatile uint32_t latestSampleAtMillis = 0;
volatile uint8_t ppgSampleProgress = 0;
char latestWindowStatus[32] = "ACQUIRING";
uint32_t lastWifiAttemptAt = 0;
uint32_t lastDisplayAt = 0;
uint32_t lastSerialAt = 0;

bool beginMotionSensor() {
  Wire.beginTransmission(kMpuAddress);
  Wire.write(kMpuPowerRegister);
  Wire.write(static_cast<uint8_t>(0x00));
  if (Wire.endTransmission() != 0) return false;
  delay(50);

  Wire.beginTransmission(kMpuAddress);
  Wire.write(kMpuAccelConfigRegister);
  Wire.write(static_cast<uint8_t>(0x00));  // +/-2 g, values remain raw ADC counts.
  return Wire.endTransmission() == 0;
}

bool readMotionRaw(int16_t& x, int16_t& y, int16_t& z) {
  Wire.beginTransmission(kMpuAddress);
  Wire.write(kMpuAccelOutputRegister);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(kMpuAddress, static_cast<uint8_t>(6), static_cast<uint8_t>(true)) != 6) {
    while (Wire.available()) Wire.read();
    return false;
  }
  const auto readSignedWord = []() -> int16_t {
    const uint16_t high = static_cast<uint8_t>(Wire.read());
    const uint16_t low = static_cast<uint8_t>(Wire.read());
    return static_cast<int16_t>((high << 8) | low);
  };
  x = readSignedWord();
  y = readSignedWord();
  z = readSignedWord();
  return true;
}

bool readMax30102FifoSample(uint32_t& red, uint32_t& ir) {
  // Drain the sensor FIFO directly. The SparkFun helper's software ring has
  // only four slots, so a four-sample batch can wrap its head onto its tail.
  Wire.beginTransmission(MAX30105_ADDRESS);
  Wire.write(kMax30102FifoDataRegister);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(MAX30105_ADDRESS, static_cast<uint8_t>(6), static_cast<uint8_t>(true)) != 6) {
    while (Wire.available()) Wire.read();
    return false;
  }

  const auto read18Bit = []() -> uint32_t {
    const uint32_t high = static_cast<uint8_t>(Wire.read());
    const uint32_t middle = static_cast<uint8_t>(Wire.read());
    const uint32_t low = static_cast<uint8_t>(Wire.read());
    return ((high << 16) | (middle << 8) | low) & 0x3FFFF;
  };
  red = read18Bit();
  ir = read18Bit();
  return true;
}

bool currentEpochMilliseconds(uint64_t& epochMs) {
  timeval now{};
  if (gettimeofday(&now, nullptr) != 0 || now.tv_sec < 1700000000) return false;
  epochMs = static_cast<uint64_t>(now.tv_sec) * 1000ULL + static_cast<uint64_t>(now.tv_usec / 1000);
  return true;
}

bool latestWindowIsFresh() {
  portENTER_CRITICAL(&sensorStateMux);
  const uint32_t completedAt = latestWindowAtMillis;
  portEXIT_CRITICAL(&sensorStateMux);
  return completedAt != 0 && millis() - completedAt <= kEstimateFreshnessMs;
}

uint16_t axisRange(const PpgSample* samples, size_t count, int axis) {
  int32_t minimum = 32767;
  int32_t maximum = -32768;
  for (size_t i = 0; i < count; ++i) {
    const int32_t value = axis == 0 ? samples[i].accelX : (axis == 1 ? samples[i].accelY : samples[i].accelZ);
    if (value < minimum) minimum = value;
    if (value > maximum) maximum = value;
  }
  return static_cast<uint16_t>(maximum - minimum);
}

void copyWindowStatus(const char* status) {
  portENTER_CRITICAL(&sensorStateMux);
  strncpy(latestWindowStatus, status, sizeof(latestWindowStatus) - 1);
  latestWindowStatus[sizeof(latestWindowStatus) - 1] = '\0';
  portEXIT_CRITICAL(&sensorStateMux);
}

void queueDiagnostic(const char* message) {
  if (diagnosticQueue == nullptr || message == nullptr) return;
  FirmwareDiagnostic diagnostic{};
  strncpy(diagnostic.message, message, sizeof(diagnostic.message) - 1);
  xQueueSend(diagnosticQueue, &diagnostic, 0);
}

void assessAndQueueWindow(const PpgSample* samples) {
  PpgWindow window{};
  memcpy(window.samples, samples, sizeof(window.samples));

  uint64_t irTotal = 0;
  bool adcClipped = false;
  for (size_t i = 0; i < BUFFER_SIZE; ++i) {
    irTotal += samples[i].ir;
    adcClipped = adcClipped || samples[i].ir >= 0x3FFFF || samples[i].red >= 0x3FFFF;
  }
  const bool contactDetected = (irTotal / BUFFER_SIZE) >= kContactIrThreshold;
  const uint32_t sampleDurationMs = samples[BUFFER_SIZE - 1].sampledAtMillis - samples[0].sampledAtMillis;
  const uint32_t calculatedRateTenthsHz = sampleDurationMs == 0
      ? 0
      : static_cast<uint32_t>(((BUFFER_SIZE - 1) * 10000UL + sampleDurationMs / 2) / sampleDurationMs);
  const bool timingValid = calculatedRateTenthsHz >= kMinimumPpgRateTenthsHz &&
                           calculatedRateTenthsHz <= kMaximumPpgRateTenthsHz;
  const uint16_t xRange = axisRange(samples, BUFFER_SIZE, 0);
  const uint16_t yRange = axisRange(samples, BUFFER_SIZE, 1);
  const uint16_t zRange = axisRange(samples, BUFFER_SIZE, 2);
  const bool motionDetected = xRange > kMotionRangeThresholdRaw ||
                              yRange > kMotionRangeThresholdRaw ||
                              zRange > kMotionRangeThresholdRaw;
  window.experimentalPulseBpm = 0;
  window.experimentalSpo2 = 0;
  window.pulseValid = false;
  window.spo2Valid = false;
  const char* windowStatus = "SIGNAL POOR";
  bool algorithmRan = false;
  int32_t algorithmPulse = -999;
  int32_t algorithmSpo2 = -999;
  int8_t algorithmPulseValid = 0;
  int8_t algorithmSpo2Valid = 0;
  if (!timingValid) {
    windowStatus = "TIMING POOR";
  } else if (!contactDetected) {
    windowStatus = "NO FINGER";
  } else if (motionDetected) {
    windowStatus = "MOTION";
  } else if (adcClipped) {
    windowStatus = "SIGNAL CLIPPED";
  } else {
    uint32_t irBuffer[BUFFER_SIZE];
    uint32_t redBuffer[BUFFER_SIZE];
    for (size_t i = 0; i < BUFFER_SIZE; ++i) {
      irBuffer[i] = samples[i].ir;
      redBuffer[i] = samples[i].red;
    }

    algorithmRan = true;
    maxim_heart_rate_and_oxygen_saturation(
        irBuffer, BUFFER_SIZE, redBuffer, &algorithmSpo2, &algorithmSpo2Valid,
        &algorithmPulse, &algorithmPulseValid);

    window.pulseValid = algorithmPulseValid == 1 && algorithmPulse >= 30 && algorithmPulse <= 240;
    // Match the backend's accepted SpO2 range; lower algorithm outputs remain unavailable.
    window.spo2Valid = algorithmSpo2Valid == 1 && algorithmSpo2 >= 50 && algorithmSpo2 <= 100;
    window.experimentalPulseBpm = window.pulseValid ? algorithmPulse : 0;
    window.experimentalSpo2 = window.spo2Valid ? algorithmSpo2 : 0;
    if (window.pulseValid && window.spo2Valid) windowStatus = "BPM VALID / SpO2 EST";
    else if (window.pulseValid) windowStatus = "BPM VALID";
    else if (window.spo2Valid) windowStatus = "SpO2 ESTIMATE";
  }

  uint64_t epochEndMs = 0;
  if (currentEpochMilliseconds(epochEndMs)) {
    window.windowStartMs = epochEndMs - sampleDurationMs;
    window.measuredAtMs = epochEndMs;
    window.timestampValid = true;
  } else if (window.pulseValid || window.spo2Valid) {
    // Compute locally even when NTP is not ready; only transmission needs UTC.
    windowStatus = "TIME SYNC PENDING";
  }

  portENTER_CRITICAL(&sensorStateMux);
  latestWindowHasPulse = window.pulseValid;
  latestWindowHasSpo2 = window.spo2Valid;
  latestPulseBpm = window.experimentalPulseBpm;
  latestSpo2 = window.experimentalSpo2;
  latestWindowAtMillis = millis();
  strncpy(latestWindowStatus, windowStatus, sizeof(latestWindowStatus) - 1);
  latestWindowStatus[sizeof(latestWindowStatus) - 1] = '\0';
  portEXIT_CRITICAL(&sensorStateMux);

  if (window.timestampValid && ppgWindowQueue != nullptr && xQueueSend(ppgWindowQueue, &window, 0) != pdTRUE) {
    // Never block acquisition on a slow or disconnected network. The next
    // complete window will replace the missed display/telemetry interval.
    copyWindowStatus("UPLOAD QUEUE FULL");
  }

  char diagnostic[kDiagnosticMessageLength];
  snprintf(diagnostic, sizeof(diagnostic),
           "WINDOW_COMPLETE n=%u duration_ms=%lu measured_rate=%lu.%luHz IRmean=%lu motion=%u/%u/%u algorithm=%s pulse=%ld(valid=%d) spo2=%ld(valid=%d) result=%s",
           static_cast<unsigned>(BUFFER_SIZE),
           static_cast<unsigned long>(sampleDurationMs),
           static_cast<unsigned long>(calculatedRateTenthsHz / 10),
           static_cast<unsigned long>(calculatedRateTenthsHz % 10),
           static_cast<unsigned long>(irTotal / BUFFER_SIZE),
           static_cast<unsigned>(xRange), static_cast<unsigned>(yRange), static_cast<unsigned>(zRange),
           algorithmRan ? "RUN" : "SKIP",
           static_cast<long>(algorithmPulse), static_cast<int>(algorithmPulseValid),
           static_cast<long>(algorithmSpo2), static_cast<int>(algorithmSpo2Valid), windowStatus);
  queueDiagnostic(diagnostic);
}

void ppgSamplerTask(void*) {
  PpgSample window[BUFFER_SIZE];
  size_t windowCount = 0;
  uint32_t lastOverflowCheckAt = 0;

  for (;;) {
    if (!opticalSensorReady || i2cMutex == nullptr) {
      vTaskDelay(pdMS_TO_TICKS(10));
      continue;
    }

    PpgSample freshSamples[kMax30102FifoCapacity];
    uint8_t freshCount = 0;
    bool overflowDetected = false;
    bool fifoReadFailed = false;
    bool motionReadFailed = false;
    uint32_t observedAtMillis = 0;
    const uint32_t nowMs = millis();

    if (xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(20)) != pdTRUE) {
      vTaskDelay(pdMS_TO_TICKS(1));
      continue;
    }

    if (nowMs - lastOverflowCheckAt >= kOverflowPollIntervalMs) {
      lastOverflowCheckAt = nowMs;
      overflowDetected = opticalSensor.readRegister8(MAX30105_ADDRESS, kMax30102OverflowRegister) != 0;
    }

    if (overflowDetected) {
      opticalSensor.clearFIFO();
    } else {
      const uint8_t readPointer = opticalSensor.getReadPointer();
      const uint8_t writePointer = opticalSensor.getWritePointer();
      uint8_t unreadSamples = static_cast<uint8_t>((writePointer + 32 - readPointer) & 0x1F);
      while (unreadSamples > 0 && freshCount < kMax30102FifoCapacity) {
        PpgSample& sample = freshSamples[freshCount];
        if (!readMax30102FifoSample(sample.red, sample.ir)) {
          fifoReadFailed = true;
          break;
        }
        if (!readMotionRaw(sample.accelX, sample.accelY, sample.accelZ)) {
          motionReadFailed = true;
          break;
        }
        --unreadSamples;
        ++freshCount;
      }
      if (fifoReadFailed || motionReadFailed) opticalSensor.clearFIFO();
      if (freshCount > 0) observedAtMillis = millis();
    }
    xSemaphoreGive(i2cMutex);

    if (overflowDetected || fifoReadFailed || motionReadFailed) {
      char diagnostic[kDiagnosticMessageLength];
      snprintf(diagnostic, sizeof(diagnostic), "WINDOW_RESET reason=%s discarded_samples=%u",
               overflowDetected ? "FIFO_OVERRUN" : (fifoReadFailed ? "PPG_READ_ERROR" : "MPU_READ_ERROR"),
               static_cast<unsigned>(windowCount));
      queueDiagnostic(diagnostic);
      windowCount = 0;
      portENTER_CRITICAL(&sensorStateMux);
      ppgSampleProgress = 0;
      portEXIT_CRITICAL(&sensorStateMux);
      if (overflowDetected) copyWindowStatus("FIFO OVERRUN");
      else if (fifoReadFailed) copyWindowStatus("PPG READ ERROR");
      else {
        motionSensorReady = false;
        copyWindowStatus("MPU READ ERROR");
      }
      vTaskDelay(pdMS_TO_TICKS(1));
      continue;
    }
    if (freshCount > 0) motionSensorReady = true;

    for (uint8_t i = 0; i < freshCount; ++i) {
      PpgSample sample = freshSamples[i];
      // FIFO records remain ordered even if this task is briefly delayed. Do not
      // discard an otherwise complete window based on task wake-up jitter; a
      // hardware FIFO overflow or I2C read failure is the evidence of data loss.
      const uint32_t remaining = static_cast<uint32_t>(freshCount - i - 1) * kPpgSampleIntervalMs;
      sample.sampledAtMillis = observedAtMillis - remaining;
      if (sample.sampledAtMillis == 0) {
        windowCount = 0;
        portENTER_CRITICAL(&sensorStateMux);
        ppgSampleProgress = 0;
        portEXIT_CRITICAL(&sensorStateMux);
        copyWindowStatus("BAD SAMPLE TIME");
        queueDiagnostic("WINDOW_RESET reason=BAD_SAMPLE_TIME");
        continue;
      }
      if (windowCount < BUFFER_SIZE) window[windowCount++] = sample;
      portENTER_CRITICAL(&sensorStateMux);
      irCount = sample.ir;
      redCount = sample.red;
      accelXRaw = sample.accelX;
      accelYRaw = sample.accelY;
      accelZRaw = sample.accelZ;
      latestSampleAtMillis = sample.sampledAtMillis;
      ppgSampleProgress = static_cast<uint8_t>(windowCount);
      portEXIT_CRITICAL(&sensorStateMux);
      if (windowCount == BUFFER_SIZE) {
        assessAndQueueWindow(window);
        windowCount = 0;
        portENTER_CRITICAL(&sensorStateMux);
        ppgSampleProgress = 0;
        portEXIT_CRITICAL(&sensorStateMux);
      }
    }

    if (freshCount == 0) vTaskDelay(pdMS_TO_TICKS(1));
  }
}

void drawStatus(const char* status) {
  char line[40];
  char statusText[sizeof(latestWindowStatus)];
  uint32_t displayIr;
  uint32_t displayRed;
  int16_t displayX;
  int16_t displayY;
  int16_t displayZ;
  int32_t displayPulse;
  int32_t displaySpo2;
  bool pulseValid;
  bool spo2Valid;
  uint32_t windowAt;

  portENTER_CRITICAL(&sensorStateMux);
  displayIr = irCount;
  displayRed = redCount;
  displayX = accelXRaw;
  displayY = accelYRaw;
  displayZ = accelZRaw;
  displayPulse = latestPulseBpm;
  displaySpo2 = latestSpo2;
  pulseValid = latestWindowHasPulse;
  spo2Valid = latestWindowHasSpo2;
  windowAt = latestWindowAtMillis;
  strncpy(statusText, latestWindowStatus, sizeof(statusText) - 1);
  statusText[sizeof(statusText) - 1] = '\0';
  portEXIT_CRITICAL(&sensorStateMux);

  const bool estimateFresh = windowAt != 0 && millis() - windowAt <= kEstimateFreshnessMs;
  const char* visibleStatus = status != nullptr ? status : statusText;
  if (i2cMutex != nullptr && xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(50)) != pdTRUE) return;
  display.clearBuffer();
  display.setFont(u8g2_font_4x6_tf);
  display.drawStr(0, 6, "CareLoop DEMO / NOT MEDICAL");
  display.setFont(u8g2_font_5x8_tf);
  snprintf(line, sizeof(line), "IR:%lu RED:%lu", static_cast<unsigned long>(displayIr),
           static_cast<unsigned long>(displayRed));
  display.drawStr(0, 15, line);
  if (estimateFresh && pulseValid) snprintf(line, sizeof(line), "HR:%ld BPM EXP", static_cast<long>(displayPulse));
  else snprintf(line, sizeof(line), "HR:-- BPM EXP");
  display.drawStr(0, 24, line);
  if (estimateFresh && spo2Valid) snprintf(line, sizeof(line), "SpO2:%ld%% EXP ONLY", static_cast<long>(displaySpo2));
  else snprintf(line, sizeof(line), "SpO2:--%% EXP ONLY");
  display.drawStr(0, 33, line);
  snprintf(line, sizeof(line), "AX:%d AY:%d", displayX, displayY);
  display.drawStr(0, 42, line);
  snprintf(line, sizeof(line), "AZ:%d", displayZ);
  display.drawStr(0, 51, line);
  display.drawStr(0, 60, visibleStatus);
  display.sendBuffer();
  if (i2cMutex != nullptr) xSemaphoreGive(i2cMutex);
}

void connectWifiIfDue(uint32_t nowMs) {
  if (WiFi.status() == WL_CONNECTED || nowMs - lastWifiAttemptAt < kWifiRetryIntervalMs) return;
  lastWifiAttemptAt = nowMs;
  WiFi.mode(WIFI_STA);
  WiFi.begin(CARELOOP_WIFI_SSID, CARELOOP_WIFI_PASSWORD);
  Serial.println("Connecting to configured Wi-Fi...");
}

bool sendPpgWindow(const PpgWindow& window) {
  if (WiFi.status() != WL_CONNECTED) return false;
  const uint64_t startMs = window.windowStartMs;
  const uint64_t endMs = window.measuredAtMs;
  if (!window.timestampValid || startMs == 0 || endMs <= startMs) {
    Serial.println("PPG window has no valid device timestamp; not sent.");
    return false;
  }

  String url(CARELOOP_RAW_API_URL);
  const String rawPath = "/device/raw-readings";
  if (!url.endsWith(rawPath)) {
    Serial.println("Configured API URL does not end with the expected raw-reading path.");
    return false;
  }
  url.remove(url.length() - rawPath.length());
  url += "/device/ppg-windows";

  String body;
  body.reserve(15000);
  body = "{\"device_id\":\"";
  body += CARELOOP_DEVICE_ID;
  body += "\",\"window_start_ms\":";
  body += String(static_cast<unsigned long long>(startMs));
  body += ",\"measured_at_ms\":";
  body += String(static_cast<unsigned long long>(endMs));
  body += ",\"sample_rate_hz\":";
  body += String(FreqS);
  body += ",\"algorithm_id\":\"";
  body += kPpgAlgorithmId;
  body += "\",\"experimental_pulse_bpm\":";
  body += window.pulseValid ? String(window.experimentalPulseBpm) : String("null");
  body += ",\"experimental_spo2_percent\":";
  body += window.spo2Valid ? String(window.experimentalSpo2) : String("null");
  body += ",\"samples\":[";
  for (size_t i = 0; i < BUFFER_SIZE; ++i) {
    const PpgSample& sample = window.samples[i];
    if (i > 0) body += ',';
    char sampleJson[144];
    const int length = snprintf(
        sampleJson,
        sizeof(sampleJson),
        "{\"ir_count\":%lu,\"red_count\":%lu,\"accel_x_raw\":%d,\"accel_y_raw\":%d,\"accel_z_raw\":%d}",
        static_cast<unsigned long>(sample.ir),
        static_cast<unsigned long>(sample.red),
        sample.accelX,
        sample.accelY,
        sample.accelZ);
    if (length <= 0 || static_cast<size_t>(length) >= sizeof(sampleJson)) return false;
    body += sampleJson;
  }
  body += "]}";

  WiFiClient client;
  HTTPClient http;
  http.setConnectTimeout(4000);
  http.setTimeout(5000);
  if (!http.begin(client, url)) {
    Serial.println("Could not open the configured CareLoop API URL.");
    return false;
  }
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", CARELOOP_DEVICE_KEY);
  const int responseCode = http.POST(body);
  Serial.printf("Experimental PPG window request completed (HTTP %d).\n", responseCode);
  http.end();
  return responseCode == 201 || responseCode == 200;
}
}  // namespace

void setup() {
  Serial.begin(115200);
  i2cMutex = xSemaphoreCreateMutex();
  ppgWindowQueue = xQueueCreate(2, sizeof(PpgWindow));
  diagnosticQueue = xQueueCreate(4, sizeof(FirmwareDiagnostic));
  Wire.begin(21, 22);
  display.begin();
  drawStatus("Starting sensors...");

  opticalSensorReady = opticalSensor.begin(Wire, I2C_SPEED_FAST);
  if (opticalSensorReady) {
    // Sensor conversions run at 100 SPS; averaging four FIFO samples gives
    // the algorithm's expected effective 25 SPS, 100 points over four seconds.
    opticalSensor.setup(kPpgLedAmplitude, 4, 2, 100, 411, 4096);
    opticalSensor.setPulseAmplitudeRed(kPpgLedAmplitude);
    opticalSensor.setPulseAmplitudeIR(kPpgLedAmplitude);
    opticalSensor.setPulseAmplitudeGreen(0);
    Serial.println("MAX30102 configured for 25 FIFO samples/s; balanced red/IR LED current.");
  } else {
    Serial.println("MAX30102 not detected; PPG telemetry is paused.");
  }

  motionSensorReady = beginMotionSensor();
  if (!motionSensorReady) Serial.println("MPU6050 not detected; PPG telemetry is paused.");

  WiFi.mode(WIFI_STA);
  WiFi.begin(CARELOOP_WIFI_SSID, CARELOOP_WIFI_PASSWORD);
  lastWifiAttemptAt = millis();
  configTime(0, 0, "pool.ntp.org", "time.nist.gov");
  if (opticalSensorReady && motionSensorReady && ppgWindowQueue != nullptr && i2cMutex != nullptr) {
    const BaseType_t taskCreated = xTaskCreatePinnedToCore(
        ppgSamplerTask, "ppg-sampler", 8192, nullptr, 3, nullptr, 1);
    if (taskCreated != pdPASS) {
      opticalSensorReady = false;
      Serial.println("Could not start the PPG acquisition task; telemetry is paused.");
    }
  }
  drawStatus("Waiting for Wi-Fi / NTP");
}

void loop() {
  const uint32_t nowMs = millis();
  connectWifiIfDue(nowMs);

  if (WiFi.status() == WL_CONNECTED && ppgWindowQueue != nullptr) {
    PpgWindow window;
    if (xQueueReceive(ppgWindowQueue, &window, 0) == pdTRUE) sendPpgWindow(window);
  }

  if (nowMs - lastDisplayAt >= kDisplayRefreshIntervalMs) {
    lastDisplayAt = nowMs;
    const char* displayStatus = nullptr;
    char acquiringStatus[sizeof(latestWindowStatus)];
    uint32_t sampleAt = 0;
    uint8_t sampleProgress = 0;
    portENTER_CRITICAL(&sensorStateMux);
    sampleAt = latestSampleAtMillis;
    sampleProgress = ppgSampleProgress;
    portEXIT_CRITICAL(&sensorStateMux);

    if (!opticalSensorReady) displayStatus = "MAX30102 missing";
    else if (!motionSensorReady) displayStatus = "MPU6050 missing";
    else if (sampleAt == 0 || nowMs - sampleAt > 3000) displayStatus = "NO PPG SAMPLES";
    else if (!latestWindowIsFresh()) {
      snprintf(acquiringStatus, sizeof(acquiringStatus), "ACQUIRING %u/100", static_cast<unsigned>(sampleProgress));
      displayStatus = acquiringStatus;
    } else if (WiFi.status() != WL_CONNECTED) displayStatus = "WIFI OFFLINE";
    drawStatus(displayStatus);
  }
  if (nowMs - lastSerialAt >= 1000) {
    lastSerialAt = nowMs;
    char serialStatus[sizeof(latestWindowStatus)];
    uint8_t sampleProgress = 0;
    portENTER_CRITICAL(&sensorStateMux);
    sampleProgress = ppgSampleProgress;
    strncpy(serialStatus, latestWindowStatus, sizeof(serialStatus) - 1);
    serialStatus[sizeof(serialStatus) - 1] = '\0';
    portEXIT_CRITICAL(&sensorStateMux);
    Serial.printf("RAW IR=%lu RED=%lu AX=%d AY=%d AZ=%d | PPG %u/100 | last_window=%s | fresh=%s",
                  static_cast<unsigned long>(irCount),
                  static_cast<unsigned long>(redCount),
                  accelXRaw,
                  accelYRaw,
                  accelZRaw,
                  static_cast<unsigned>(sampleProgress),
                  serialStatus,
                  latestWindowIsFresh() ? "yes" : "no");
    if (latestWindowIsFresh() && latestWindowHasPulse && latestWindowHasSpo2) {
      Serial.printf(" | Experimental only: pulse=%ld BPM, SpO2=%ld%%\n",
                    static_cast<long>(latestPulseBpm), static_cast<long>(latestSpo2));
    } else {
      Serial.println(" | Experimental estimates unavailable");
    }
  }
  FirmwareDiagnostic diagnostic{};
  while (diagnosticQueue != nullptr && xQueueReceive(diagnosticQueue, &diagnostic, 0) == pdTRUE) {
    Serial.println(diagnostic.message);
  }
  delay(5);
}
