
import os
import json

from pathlib import Path

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

from backend.firebase_service import (
    get_active_session,
    save_measurement,
    update_device_status
)

from backend.signal_processing import (
    process_batch,
    reset_buffers
)


# =====================================
# Configuration
# =====================================

BASE_DIR = Path(__file__).resolve().parent.parent

ENV_PATH = BASE_DIR / ".env"
CA_CERT_PATH = BASE_DIR / "certs" / "emqxsl-ca.crt"

load_dotenv(ENV_PATH)


# =====================================
# MQTT credentials
# =====================================

MQTT_BROKER = os.getenv("MQTT_BROKER")
MQTT_PORT = int(os.getenv("MQTT_PORT", "8883"))

MQTT_USERNAME = os.getenv("MQTT_USERNAME")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD")

MQTT_CLIENT_ID = os.getenv(
    "MQTT_CLIENT_ID",
    "iot-backend-01"
)


# =====================================
# MQTT topics
# =====================================

SENSORS_TOPIC = "iot/device01/sensors"
STATUS_TOPIC = "iot/device01/status"

DEVICE_ID = "device01"


# =====================================
# Device state
# =====================================

last_device_status = None


# =====================================
# MQTT callbacks
# =====================================

def on_connect(client, userdata, flags, reason_code, properties):

    if reason_code.is_failure:

        print("MQTT connection failed:", reason_code)
        return

    print("\nConnected to EMQX Cloud!")

    client.subscribe(SENSORS_TOPIC, qos=1)
    client.subscribe(STATUS_TOPIC, qos=1)

    print("Subscribed to sensor and status topics.")


def on_message(client, userdata, message):

    global last_device_status

    topic = message.topic

    try:

        payload = message.payload.decode("utf-8")

        # =================================
        # Device status
        # =================================

        if topic == STATUS_TOPIC:

            device_status = payload.strip().upper()

            print("\nDevice status:", device_status)

            allowed_statuses = [
                "READY",
                "MEASURING",
                "STOPPED"
            ]

            if device_status not in allowed_statuses:

                print("Unknown device status:", device_status)
                return

            active_session = get_active_session(DEVICE_ID)

            if active_session is None:

                print("No prepared session for this device.")
                return

            # Update Firestore status
            update_device_status(
                DEVICE_ID,
                device_status
            )

            # Reset signal buffers when measurement starts
            if (
                device_status == "MEASURING"
                and last_device_status != "MEASURING"
            ):

                reset_buffers()

                print("Signal buffers reset for new session.")

            if device_status == "READY":

                print("Device is ready for measurement.")

            elif device_status == "MEASURING":

                print("Measurement started.")

            elif device_status == "STOPPED":

                print("Measurement stopped.")

            last_device_status = device_status

            return

        # =================================
        # Sensor measurements
        # =================================

        if topic == SENSORS_TOPIC:

            data = json.loads(payload)

            device_id = data.get("deviceId")

            if device_id != DEVICE_ID:

                print("Unknown device:", device_id)
                return

            pulse_samples = data.get("pulseSamples")
            gsr_samples = data.get("gsrSamples")

            pulse_interval = data.get("pulseIntervalMs")
            gsr_interval = data.get("gsrIntervalMs")

            # =================================
            # Validate received data
            # =================================

            if not isinstance(pulse_samples, list):

                raise ValueError("Invalid Pulse samples.")

            if not isinstance(gsr_samples, list):

                raise ValueError("Invalid GSR samples.")

            if len(pulse_samples) != 100:

                raise ValueError("Expected 100 Pulse samples.")

            if len(gsr_samples) != 10:

                raise ValueError("Expected 10 GSR samples.")

            if not all(
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                for value in pulse_samples + gsr_samples
            ):

                raise ValueError("Sensor samples must be numeric.")

            if pulse_interval != 5:

                raise ValueError("Unexpected Pulse sampling interval.")

            if gsr_interval != 50:

                raise ValueError("Unexpected GSR sampling interval.")

            # =================================
            # Check active measurement session
            # =================================

            active_session = get_active_session(device_id)

            if active_session is None:

                print("No active session. Sensor data ignored.")
                return

            if active_session["status"] != "MEASURING":

                print("Device is not measuring. Data ignored.")
                return
            if last_device_status != "MEASURING":

                reset_buffers()

                last_device_status = "MEASURING"

                print("Signal buffers synchronized with active session.")

            

            # =================================
            # Process sensor signals
            # =================================

            results = process_batch(
                pulse_samples,
                gsr_samples,
                pulse_interval,
                gsr_interval
            )

            # =================================
            # Save measurements to Firestore
            # =================================

            save_measurement(
                uid=active_session["uid"],
                session_id=active_session["sessionId"],
                bpm=results["bpm"],
                gsr_conductance_us=results["gsrConductanceUs"],
                gsr_change_percent=results["gsrChangePercent"],
                response_level=results["physiologicalResponseLevel"]
            )

            # =================================
            # Display processing results
            # =================================

            print("\n========== SENSOR BATCH ==========")

            print("Device ID:", device_id)

            print("Session ID:", active_session["sessionId"])

            print("Pulse samples received:", len(pulse_samples))
            print("GSR samples received:", len(gsr_samples))

            print("Pulse sample rate: 200 Hz")
            print("GSR sample rate: 20 Hz")

            if results["bpm"] is not None:

                print("Heart rate:", results["bpm"], "BPM")

            else:

                print("Heart rate: Collecting signal data...")

            if results["gsrConductanceUs"] is not None:

                print(
                    "GSR Conductance:",
                    results["gsrConductanceUs"],
                    "µS"
                )

            else:

                print("GSR Conductance: Collecting signal data...")

            if results["gsrChangePercent"] is not None:

                print(
                    "GSR Change:",
                    results["gsrChangePercent"],
                    "%"
                )

            else:

                print("GSR Change: Calibrating...")

            print(
                "Physiological Response:",
                results["physiologicalResponseLevel"]
            )

            print("Measurement saved to Firestore.")
            print("==================================")


    except (
        ValueError,
        TypeError,
        KeyError,
        json.JSONDecodeError
    ) as error:

        print("\nSensor data processing error:", error)

    except Exception as error:

        print("\nMQTT message handling error:", error)


# =====================================
# MQTT disconnect callback
# =====================================

def on_disconnect(
    client,
    userdata,
    disconnect_flags,
    reason_code,
    properties
):

    if reason_code.is_failure:

        print("\n========== UNEXPECTED MQTT DISCONNECT ==========")
        print("Reason code:", reason_code)
        print("Reason code value:", reason_code.value)
        print("Disconnect flags:", disconnect_flags)

    else:

        print("\nMQTT disconnected normally.")

    print("Client connected:", client.is_connected())
    print("===============================================")


# =====================================
# MQTT logging
# =====================================

def on_log(client, userdata, level, buf):

    print("\nMQTT LOG:", buf)


# =====================================
# Start MQTT client
# =====================================

def start_mqtt_client():

    if not all([
        MQTT_BROKER,
        MQTT_USERNAME,
        MQTT_PASSWORD,
        MQTT_CLIENT_ID
    ]):

        raise ValueError(
            "Missing MQTT configuration in .env file."
        )

    if not CA_CERT_PATH.exists():

        raise FileNotFoundError(
            f"CA certificate not found: {CA_CERT_PATH}"
        )

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=MQTT_CLIENT_ID,
        protocol=mqtt.MQTTv311
    )

    client.username_pw_set(
        MQTT_USERNAME,
        MQTT_PASSWORD
    )

    client.tls_set(
        ca_certs=str(CA_CERT_PATH)
    )

    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect
    client.on_log = on_log

    print("Connecting to EMQX Cloud...")

    client.connect(
        MQTT_BROKER,
        MQTT_PORT,
        keepalive=60
    )

    client.loop_forever()


# =====================================
# Main
# =====================================

if __name__ == "__main__":

    start_mqtt_client()
