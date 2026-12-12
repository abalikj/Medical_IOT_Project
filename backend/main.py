
import hmac
import json

from fastapi import Header

from backend.device_message_handler import handle_device_message


import os
from pathlib import Path

import paho.mqtt.client as mqtt

from dotenv import load_dotenv

from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from fastapi.middleware.cors import CORSMiddleware

from pydantic import BaseModel

from firebase_admin import auth

from backend.firebase_service import (
    verify_user_token,
    create_user_profile,
    create_session,
    cancel_prepared_session,
    get_active_session,
    update_device_status
)


# =====================================
# Configuration
# =====================================

BASE_DIR = Path(__file__).resolve().parent.parent

ENV_PATH = BASE_DIR / ".env"
CA_CERT_PATH = BASE_DIR / "certs" / "emqxsl-ca.crt"

load_dotenv(ENV_PATH)


# =====================================
# MQTT configuration
# =====================================

MQTT_BROKER = os.getenv("MQTT_BROKER")
MQTT_PORT = int(os.getenv("MQTT_PORT", "8883"))

MQTT_USERNAME = os.getenv("MQTT_USERNAME")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD")

MQTT_API_CLIENT_ID = os.getenv(
    "MQTT_API_CLIENT_ID",
    "iot-api-controller-01"
)

COMMAND_TOPIC = "iot/device01/cmd"

DEVICE_ID = "device01"

# =====================================
# EMQX HTTP Integration
# =====================================

EMQX_INGEST_API_KEY = os.getenv("EMQX_INGEST_API_KEY")

SENSORS_TOPIC = "iot/device01/sensors"
STATUS_TOPIC = "iot/device01/status"


# =====================================
# FastAPI application
# =====================================

app = FastAPI(
    title="PhysioSense Backend",
    description="Backend API for physiological monitoring",
    version="1.0.0"
)

FRONTEND_ORIGINS = os.getenv(
    "FRONTEND_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173"
)

allowed_origins = [
    origin.strip()
    for origin in FRONTEND_ORIGINS.split(",")
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# =====================================
# Authentication
# =====================================

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme)
):

    if credentials is None:

        raise HTTPException(
            status_code=401,
            detail="Authentication token is missing"
        )

    try:

        decoded_token = verify_user_token(
            credentials.credentials
        )

        return decoded_token

    except (
        auth.InvalidIdTokenError,
        auth.ExpiredIdTokenError,
        auth.RevokedIdTokenError,
        auth.UserDisabledError
    ):

        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token"
        )


# =====================================
# Request models
# =====================================

class PrepareSessionRequest(BaseModel):
    
    sessionType: str
    
class MqttIngestRequest(BaseModel):

    topic: str
    payload: str | dict

    


# =====================================
# MQTT command publisher
# =====================================

def publish_mqtt_command(command):

    if not all([
        MQTT_BROKER,
        MQTT_USERNAME,
        MQTT_PASSWORD
    ]):

        raise RuntimeError(
            "Missing MQTT configuration in .env file."
        )

    if not CA_CERT_PATH.exists():

        raise FileNotFoundError(
            "EMQX CA certificate not found."
        )

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=MQTT_API_CLIENT_ID,
        protocol=mqtt.MQTTv311
    )

    client.username_pw_set(
        MQTT_USERNAME,
        MQTT_PASSWORD
    )

    client.tls_set(
        ca_certs=str(CA_CERT_PATH)
    )

    try:

        client.connect(
            MQTT_BROKER,
            MQTT_PORT,
            keepalive=60
        )

        client.loop_start()

        result = client.publish(
            COMMAND_TOPIC,
            command,
            qos=1
        )

        result.wait_for_publish(timeout=10)

        if result.rc != mqtt.MQTT_ERR_SUCCESS:

            raise RuntimeError(
                "Could not publish MQTT command."
            )

        if not result.is_published():

            raise RuntimeError(
                "MQTT command publishing timed out."
            )

    finally:

        if client.is_connected():
            client.disconnect()

        client.loop_stop()


# =====================================
# Home endpoint
# =====================================

@app.get("/")
def home():

    return {
        "message": "PhysioSense Backend is running!",
        "status": "online"
    }


# =====================================
# Health check
# =====================================

@app.get("/health")
def health_check():

    return {
        "status": "healthy"
    }


# =====================================
# Get authenticated user
# =====================================

@app.get("/auth/me")
def get_user_profile(
    current_user: dict = Depends(get_current_user)
):

    return {
        "uid": current_user["uid"],
        "email": current_user.get("email"),
        "displayName": current_user.get("name")
    }


# =====================================
# Save user profile
# =====================================

@app.post("/auth/profile")
def save_user_profile(
    current_user: dict = Depends(get_current_user)
):

    uid = current_user["uid"]
    email = current_user.get("email")
    display_name = current_user.get("name")

    create_user_profile(
        uid,
        email,
        display_name
    )

    return {
        "message": "User profile saved successfully",
        "uid": uid
    }


# =====================================
# Prepare measurement session
# =====================================

@app.post("/sessions/prepare")
def prepare_measurement(
    request: PrepareSessionRequest,
    current_user: dict = Depends(get_current_user)
):

    allowed_types = [
        "REST",
        "AFTER_ACTIVITY",
        "MENTAL_TASK",
        "RECOVERY"
    ]

    if request.sessionType not in allowed_types:

        raise HTTPException(
            status_code=400,
            detail="Invalid session type."
        )

    try:

        session_id = create_session(
            uid=current_user["uid"],
            session_type=request.sessionType,
            device_id=DEVICE_ID
        )

    except ValueError as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        )

    try:

        publish_mqtt_command("ARM")

    except Exception as error:

        try:

            cancel_prepared_session(
                uid=current_user["uid"],
                session_id=session_id,
                reason=str(error)
            )

        except Exception:

            raise HTTPException(
                status_code=500,
                detail=(
                    "ARM command failed and session cleanup "
                    "also failed. Manual backend inspection is required."
                )
            )

        raise HTTPException(
            status_code=503,
            detail=(
                "Could not prepare the device. "
                "The session preparation was cancelled."
            )
        )

    return {
        "message": "Session preparation command sent. Waiting for device confirmation.",
        "sessionId": session_id,
        "sessionType": request.sessionType,
        "status": "ARMING"
    }


# =====================================
# Start measurement
# =====================================

@app.post("/sessions/start")
def start_measurement(
    current_user: dict = Depends(get_current_user)
):

    active_session = get_active_session(DEVICE_ID)

    if active_session is None:

        raise HTTPException(
            status_code=404,
            detail="No prepared measurement session."
        )

    if active_session["uid"] != current_user["uid"]:

        raise HTTPException(
            status_code=403,
            detail="You cannot start another user's session."
        )

    # get_active_session() returns the uppercase DEVICE status.
    if active_session["status"] != "READY":

        raise HTTPException(
            status_code=409,
            detail="The device is not ready to start measurement."
        )

    try:

        publish_mqtt_command("START")

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Could not send START command to the device."
        )

    return {
        "message": "Measurement start command sent.",
        "sessionId": active_session["sessionId"],
        "status": "STARTING"
    }


# =====================================
# Stop or cancel measurement session
# =====================================

@app.post("/sessions/stop")
def stop_measurement(
    current_user: dict = Depends(get_current_user)
):

    active_session = get_active_session(DEVICE_ID)

    if active_session is None:

        raise HTTPException(
            status_code=404,
            detail="No active measurement session."
        )

    if active_session["uid"] != current_user["uid"]:

        raise HTTPException(
            status_code=403,
            detail="You cannot stop another user's session."
        )

    session_status = active_session["status"]
    session_id = active_session["sessionId"]
    uid = current_user["uid"]

    # Case 1: Device is READY, but measurement has not started.
    if session_status == "READY":

        try:

            publish_mqtt_command("STOP")

        except Exception:

            raise HTTPException(
                status_code=503,
                detail="Could not send STOP command to the device."
            )

        try:

            cancel_prepared_session(
                uid=uid,
                session_id=session_id,
                reason="Session cancelled before measurement started."
            )

        except Exception:

            raise HTTPException(
                status_code=500,
                detail=(
                    "STOP command was sent, but session cancellation "
                    "failed. Backend state requires inspection."
                )
            )

        return {
            "message": "Prepared session cancellation requested.",
            "sessionId": session_id,
            "status": "CANCELLED"
        }

    # Case 2: Device is currently MEASURING.
    if session_status == "MEASURING":

        try:

            publish_mqtt_command("STOP")

        except Exception:

            raise HTTPException(
                status_code=503,
                detail="Could not send STOP command to the device."
            )

        update_device_status(
            DEVICE_ID,
            "STOPPING"
        )

        return {
            "message": "Measurement stop command sent.",
            "sessionId": session_id,
            "status": "STOPPING"
        }

    raise HTTPException(
        status_code=409,
        detail="Session cannot be stopped in its current state."
    )


# =====================================
# EMQX HTTP message ingestion
# =====================================

@app.post("/mqtt/ingest")
def receive_mqtt_message(
    request: MqttIngestRequest,
    x_emqx_api_key: str = Header(
        default=None,
        alias="X-EMQX-API-KEY"
    )
):

    # Verify EMQX API key.

    if not EMQX_INGEST_API_KEY:

        raise HTTPException(
            status_code=500,
            detail="EMQX ingestion API key is not configured."
        )

    if (
        x_emqx_api_key is None
        or not hmac.compare_digest(
            x_emqx_api_key,
            EMQX_INGEST_API_KEY
        )
    ):

        raise HTTPException(
            status_code=401,
            detail="Invalid EMQX API key."
        )

    # Accept only the expected MQTT topics.

    if request.topic not in [
        SENSORS_TOPIC,
        STATUS_TOPIC
    ]:

        raise HTTPException(
            status_code=400,
            detail="Unsupported MQTT topic."
        )

    # Convert JSON objects to JSON text.
    # The shared handler expects sensor payloads as text.

    if isinstance(request.payload, dict):

        message_payload = json.dumps(request.payload)

    else:

        message_payload = request.payload

    # Process the message using the shared handler.

    try:

        result = handle_device_message(
            request.topic,
            message_payload
        )

        return {
            "status": "success",
            "message": "EMQX message processed.",
            "result": result
        }

    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception:

        raise HTTPException(
            status_code=500,
            detail="Error processing EMQX message."
        )

