
#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>

#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#include "certificates.h"
#include "secrets.h"


// =====================================
// Wi-Fi configuration
// =====================================


// =====================================
// EMQX MQTT configuration
// =====================================

const char* mqttServer = "y1fb6106.aka.eu-central-1.emqxsl.com";
const int mqttPort = 8883;


const char* mqttClientId = "iot-esp32-device01";


// MQTT topics
const char* sensorsTopic = "iot/device01/sensors";
const char* statusTopic = "iot/device01/status";
const char* commandTopic = "iot/device01/cmd";

// =====================================
// TLS and MQTT objects
// =====================================

WiFiClientSecure secureClient;
PubSubClient mqttClient(secureClient);

// =====================================
// OLED configuration
// =====================================

#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64

#define OLED_SDA 21
#define OLED_SCL 22

Adafruit_SSD1306 display(
    SCREEN_WIDTH,
    SCREEN_HEIGHT,
    &Wire,
    -1
);

// =====================================
// Sensor pins
// =====================================

#define PULSE_PIN 35
#define GSR_PIN 34

// =====================================
// LED and button pins
// =====================================

#define GREEN_LED 18
#define RED_LED 19

#define BUTTON_PIN 23

// =====================================
// Measurement state
// =====================================

bool measuring = false;
bool sessionAuthorized = false;

int pulseValue = 0;
int gsrValue = 0;

// =====================================
// Sample buffers
// =====================================

// Pulse: 200 samples per second
// 100 samples collected in approximately 500 ms

const int MAX_PULSE_SAMPLES = 100;

// GSR: 20 samples per second
// 10 samples collected in approximately 500 ms

const int MAX_GSR_SAMPLES = 10;

int pulseBuffer[MAX_PULSE_SAMPLES];
int gsrBuffer[MAX_GSR_SAMPLES];

int pulseCount = 0;
int gsrCount = 0;

// =====================================
// Button debounce
// =====================================

int lastButtonReading = HIGH;
int stableButtonState = HIGH;

unsigned long lastDebounceTime = 0;

const unsigned long debounceDelay = 50;

// =====================================
// Timing
// =====================================

// Pulse sampling: 5 ms = 200 Hz
unsigned long lastPulseSample = 0;
const unsigned long pulseIntervalUs = 5000;

// GSR sampling: 50 ms = 20 Hz
unsigned long lastGsrSample = 0;
const unsigned long gsrIntervalMs = 50;

// OLED update
unsigned long lastDisplayUpdate = 0;
const unsigned long displayInterval = 500;

// MQTT reconnect
unsigned long lastMqttAttempt = 0;
const unsigned long mqttReconnectInterval = 5000;

// Measurement publish retry
unsigned long lastPublishAttempt = 0;
const unsigned long publishRetryInterval = 2000;

// =====================================
// OLED display
// =====================================


void updateDisplay() {

    display.clearDisplay();

    display.setTextColor(SSD1306_WHITE);
    display.setTextSize(1);

    display.setCursor(0, 0);
    display.println("MEDICAL IoT");

    display.drawLine(0, 12, 127, 12, SSD1306_WHITE);

    if (measuring) {

        display.setCursor(0, 19);
        display.println("Status: MEASURING");

        display.setCursor(0, 32);
        display.print("Pulse Raw: ");
        display.println(pulseValue);

        display.setCursor(0, 44);
        display.print("GSR Raw: ");
        display.println(gsrValue);

    }
    else if (sessionAuthorized) {

        display.setCursor(0, 23);
        display.println("Status: READY");

        display.setCursor(0, 39);
        display.println("Session authorized");

        display.setCursor(0, 51);
        display.println("Press button to START");

    }
    else {

        display.setCursor(0, 23);
        display.println("Status: STOPPED");

        display.setCursor(0, 39);
        display.println("Waiting for session");

    }

    display.display();
}

// =====================================
// LED indicators
// =====================================

void updateLEDs() {

    if (measuring) {

        digitalWrite(GREEN_LED, HIGH);
        digitalWrite(RED_LED, LOW);

    } else {

        digitalWrite(GREEN_LED, LOW);
        digitalWrite(RED_LED, HIGH);
    }
}

// =====================================
// Publish measurement status
// =====================================

void publishStatus() {

    if (!mqttClient.connected()) {
        return;
    }

    if (measuring) {
        mqttClient.publish(statusTopic, "MEASURING");
    }
    else if (sessionAuthorized) {
        mqttClient.publish(statusTopic, "READY");
    }
    else {
        mqttClient.publish(statusTopic, "STOPPED");
    }
}

// =====================================
// Change measurement state
// =====================================

void setMeasurementState(bool newState) {

    if (newState == measuring) {
        return;
    }

    // Starting requires an authorized session
    if (newState && !sessionAuthorized) {

        Serial.println("START DENIED: No authorized session.");
        return;
    }

    measuring = newState;

    pulseCount = 0;
    gsrCount = 0;

    if (measuring) {

        Serial.println();
        Serial.println("MEASUREMENT STARTED");

        lastPulseSample = micros();
        lastGsrSample = millis();
        lastDisplayUpdate = 0;

    }
    else {

        Serial.println();
        Serial.println("MEASUREMENT STOPPED");
        Serial.println("Incomplete samples discarded.");

        // A stopped session cannot be started again
        // without a new ARM command.
        sessionAuthorized = false;
    }

    updateLEDs();
    updateDisplay();

    publishStatus();
}
// =====================================
// MQTT message callback
// =====================================

void mqttCallback(char* topic, byte* payload, unsigned int length) {

    String message = "";

    for (unsigned int i = 0; i < length; i++) {
        message += (char)payload[i];
    }

    message.trim();

    Serial.print("MQTT message received: ");
    Serial.println(message);

    if (String(topic) != commandTopic) {
        return;
    }

    if (message == "ARM") {

        if (measuring) {
            Serial.println("Cannot ARM while measuring.");
            return;
        }

        sessionAuthorized = true;

        Serial.println("SESSION AUTHORIZED.");
        Serial.println("Device is READY.");

        updateDisplay();
        publishStatus();
    }

    else if (message == "START") {

        if (!sessionAuthorized) {
            Serial.println("START DENIED: Device is not ARMED.");
            return;
        }

        setMeasurementState(true);
    }

    else if (message == "STOP") {

        if (measuring) {

            // Stop an active measurement.
            setMeasurementState(false);

        }
        else if (sessionAuthorized) {

            // Cancel a prepared session that has not started yet.
            sessionAuthorized = false;

            pulseCount = 0;
            gsrCount = 0;

            Serial.println("PREPARED SESSION CANCELLED.");
            Serial.println("Device is no longer READY.");

            updateLEDs();
            updateDisplay();
            publishStatus();

        }
        else {

            Serial.println("STOP ignored: No active or prepared session.");

        }
    }
    
}

// =====================================
// Wi-Fi connection
// =====================================

void connectWiFi() {

    WiFi.mode(WIFI_STA);

    Serial.println();
    Serial.println("Connecting to Home Wi-Fi...");

    WiFi.begin(homeSSID, homePassword);

    int attempts = 0;

    while (WiFi.status() != WL_CONNECTED && attempts < 20) {

        delay(500);
        Serial.print(".");
        attempts++;
    }

    if (WiFi.status() == WL_CONNECTED) {

        Serial.println();
        Serial.println("Connected to Home Wi-Fi!");

    } else {

        Serial.println();
        Serial.println("Home Wi-Fi unavailable!");
        Serial.println("Trying Mobile Hotspot...");

        WiFi.disconnect();
        delay(500);

        WiFi.begin(hotspotSSID, hotspotPassword);

        attempts = 0;

        while (WiFi.status() != WL_CONNECTED && attempts < 20) {

            delay(500);
            Serial.print(".");
            attempts++;
        }

        if (WiFi.status() == WL_CONNECTED) {

            Serial.println();
            Serial.println("Connected to Mobile Hotspot!");

        } else {

            Serial.println();
            Serial.println("Wi-Fi connection failed!");
            return;
        }
    }

    Serial.print("IP address: ");
    Serial.println(WiFi.localIP());
}

// =====================================
// MQTT connection
// =====================================

void reconnectMQTT() {

    if (WiFi.status() != WL_CONNECTED) {
        return;
    }

    if (mqttClient.connected()) {
        return;
    }

    unsigned long currentTime = millis();

    if (currentTime - lastMqttAttempt < mqttReconnectInterval) {
        return;
    }

    lastMqttAttempt = currentTime;

    Serial.println();
    Serial.print("Connecting to EMQX... ");

    if (mqttClient.connect(
        mqttClientId,
        mqttUsername,
        mqttPassword
    )) {

        Serial.println("CONNECTED!");

        mqttClient.subscribe(commandTopic);

        Serial.println("Subscribed to command topic.");

        publishStatus();

    } else {

        Serial.print("FAILED. State: ");
        Serial.println(mqttClient.state());
    }
}

// =====================================
// Publish sensor batches
// =====================================

bool publishMeasurements() {

    if (!mqttClient.connected()) {
        return false;
    }

    if (pulseCount == 0 || gsrCount == 0) {
        return false;
    }

    // JSON payload buffer
    char payload[1200];

    int offset = 0;

    // Create JSON header
    int written = snprintf(
        payload,
        sizeof(payload),
        "{\"deviceId\":\"device01\","
        "\"pulseIntervalMs\":5,"
        "\"gsrIntervalMs\":50,"
        "\"pulseSamples\":["
    );

    if (written < 0 || written >= sizeof(payload)) {
        Serial.println("JSON header error!");
        return false;
    }

    offset = written;

    // Add Pulse samples
    for (int i = 0; i < pulseCount; i++) {

        written = snprintf(
            payload + offset,
            sizeof(payload) - offset,
            "%s%d",
            (i == 0) ? "" : ",",
            pulseBuffer[i]
        );

        if (written < 0 || written >= sizeof(payload) - offset) {

            Serial.println("Pulse JSON buffer overflow!");
            return false;
        }

        offset += written;
    }

    // Start GSR array
    written = snprintf(
        payload + offset,
        sizeof(payload) - offset,
        "],\"gsrSamples\":["
    );

    if (written < 0 || written >= sizeof(payload) - offset) {

        Serial.println("GSR JSON header error!");
        return false;
    }

    offset += written;

    // Add GSR samples
    for (int i = 0; i < gsrCount; i++) {

        written = snprintf(
            payload + offset,
            sizeof(payload) - offset,
            "%s%d",
            (i == 0) ? "" : ",",
            gsrBuffer[i]
        );

        if (written < 0 || written >= sizeof(payload) - offset) {

            Serial.println("GSR JSON buffer overflow!");
            return false;
        }

        offset += written;
    }

    // Finish JSON object
    written = snprintf(
        payload + offset,
        sizeof(payload) - offset,
        "],\"uptimeMs\":%lu}",
        millis()
    );

    if (written < 0 || written >= sizeof(payload) - offset) {

        Serial.println("JSON ending error!");
        return false;
    }

    // Publish MQTT message
    if (mqttClient.publish(sensorsTopic, payload)) {

        Serial.println();
        Serial.println("MQTT batch published!");

        Serial.print("Pulse samples: ");
        Serial.println(pulseCount);

        Serial.print("GSR samples: ");
        Serial.println(gsrCount);

        Serial.print("Payload size: ");
        Serial.println(offset + written);

        // Reset counters only after publish() succeeds
        pulseCount = 0;
        gsrCount = 0;

        return true;

    } else {

        Serial.println("MQTT publish failed!");

        return false;
    }
}

// =====================================
// Setup
// =====================================

void setup() {

    Serial.begin(115200);

    pinMode(PULSE_PIN, INPUT);
    pinMode(GSR_PIN, INPUT);

    pinMode(GREEN_LED, OUTPUT);
    pinMode(RED_LED, OUTPUT);

    pinMode(BUTTON_PIN, INPUT_PULLUP);

    Wire.begin(OLED_SDA, OLED_SCL);

    if (!display.begin(
        SSD1306_SWITCHCAPVCC,
        0x3C
    )) {

        Serial.println("OLED initialization failed!");

        while (true) {

            digitalWrite(RED_LED, HIGH);
            delay(300);

            digitalWrite(RED_LED, LOW);
            delay(300);
        }
    }

    Serial.println();
    Serial.println("MEDICAL IoT SYSTEM");
    Serial.println("-------------------------");
    Serial.println("System initialized!");

    updateLEDs();
    updateDisplay();

    // Connect to Wi-Fi
    connectWiFi();

    // Configure TLS certificate
    secureClient.setCACert(root_ca);

    // Configure MQTT
    mqttClient.setServer(mqttServer, mqttPort);
    mqttClient.setCallback(mqttCallback);

    // Increase MQTT packet buffer
    if (mqttClient.setBufferSize(2048)) {

        Serial.println("MQTT buffer: 2048 bytes");

    } else {

        Serial.println("MQTT buffer allocation failed!");
    }

    mqttClient.setKeepAlive(60);

    Serial.println();
    Serial.println("TLS configured.");
    Serial.println("MQTT client configured.");
}

// =====================================
// Main loop
// =====================================

void loop() {

    unsigned long currentTime = millis();
    unsigned long currentMicros = micros();

    // Maintain Wi-Fi connection
    if (WiFi.status() != WL_CONNECTED) {

        WiFi.reconnect();
    }

    // Maintain MQTT connection
    reconnectMQTT();

    if (mqttClient.connected()) {

        mqttClient.loop();
    }

    // Read physical button
    int buttonReading = digitalRead(BUTTON_PIN);

    if (buttonReading != lastButtonReading) {

        lastDebounceTime = currentTime;
    }

    if (currentTime - lastDebounceTime > debounceDelay) {

        if (buttonReading != stableButtonState) {

            stableButtonState = buttonReading;

            if (stableButtonState == LOW) {

                if (measuring) {
                    setMeasurementState(false);
                }
                else if (sessionAuthorized && mqttClient.connected()) {
                    setMeasurementState(true);
                }
                else if (sessionAuthorized && !mqttClient.connected()) {
                    Serial.println("START DENIED: MQTT is disconnected.");
                }
                else {
                    Serial.println("Button ignored: No authorized session.");
                }
            }
        }
    }

    lastButtonReading = buttonReading;

    // Read sensors only while measuring
    if (measuring) {

        // =================================
        // Pulse Sensor: every 5 ms
        // =================================

        if (
            pulseCount < MAX_PULSE_SAMPLES &&
            (unsigned long)(currentMicros - lastPulseSample) >= pulseIntervalUs
        ) {

            pulseValue = analogRead(PULSE_PIN);

            pulseBuffer[pulseCount] = pulseValue;
            pulseCount++;

            lastPulseSample = currentMicros;
        }

        // =================================
        // GSR Sensor: every 50 ms
        // =================================

        if (
            gsrCount < MAX_GSR_SAMPLES &&
            currentTime - lastGsrSample >= gsrIntervalMs
        ) {

            gsrValue = analogRead(GSR_PIN);

            gsrBuffer[gsrCount] = gsrValue;
            gsrCount++;

            lastGsrSample = currentTime;
        }

        // =================================
        // Update OLED and Serial Monitor
        // =================================

        if (currentTime - lastDisplayUpdate >= displayInterval) {

            Serial.print("Pulse Raw: ");
            Serial.print(pulseValue);

            Serial.print(" | GSR Raw: ");
            Serial.println(gsrValue);

            Serial.print("Pulse collected: ");
            Serial.print(pulseCount);

            Serial.print("/");
            Serial.print(MAX_PULSE_SAMPLES);

            Serial.print(" | GSR collected: ");
            Serial.print(gsrCount);

            Serial.print("/");
            Serial.println(MAX_GSR_SAMPLES);

            updateDisplay();

            lastDisplayUpdate = currentTime;
        }

        // =================================
        // Publish when both batches are full
        // =================================

        if (
            pulseCount >= MAX_PULSE_SAMPLES &&
            gsrCount >= MAX_GSR_SAMPLES &&
            (
                lastPublishAttempt == 0 ||
                currentTime - lastPublishAttempt >= publishRetryInterval
            )
        ) {

            lastPublishAttempt = currentTime;

            if (publishMeasurements()) {
                lastPublishAttempt = 0;
            }
        }
    }
}
