
import os
import json

from pathlib import Path

import paho.mqtt.client as mqtt
from dotenv import load_dotenv





from backend.device_message_handler import handle_device_message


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

    try:

        handle_device_message(
            message.topic,
            message.payload
        )

    except (
        ValueError,
        TypeError,
        KeyError,
        json.JSONDecodeError
    ) as error:

        print("\nMQTT message processing error:", error)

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
