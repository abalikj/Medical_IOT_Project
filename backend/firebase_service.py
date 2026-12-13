
import os

import firebase_admin
from firebase_admin import credentials, firestore, auth
from pathlib import Path


# =====================================
# Firebase initialization
# =====================================

LOCAL_SERVICE_ACCOUNT_PATH = (
    Path(__file__).resolve().parent / "serviceAccountKey.json"
)

SERVICE_ACCOUNT_PATH = Path(
    os.getenv(
        "GOOGLE_APPLICATION_CREDENTIALS",
        str(LOCAL_SERVICE_ACCOUNT_PATH)
    )
)



if not SERVICE_ACCOUNT_PATH.exists():

    raise FileNotFoundError(
        f"Firebase service account file not found: {SERVICE_ACCOUNT_PATH}"
    )

if not firebase_admin._apps:

    credential = credentials.Certificate(
        str(SERVICE_ACCOUNT_PATH)
    )

    firebase_admin.initialize_app(credential)

db = firestore.client()



# =====================================
# Authentication
# =====================================

def verify_user_token(id_token):

    decoded_token = auth.verify_id_token(
        id_token,
        check_revoked=True
    )

    return decoded_token


# =====================================
# User profile
# =====================================

def create_user_profile(uid, email, display_name=None):

    user_data = {
        "email": email,
        "displayName": display_name,
        "createdAt": firestore.SERVER_TIMESTAMP
    }

    db.collection("users").document(uid).set(
        user_data,
        merge=True
    )


# =====================================
# Prepare measurement session
# =====================================


def create_session(uid, session_type, device_id="device01"):

    device_ref = (
        db.collection("devices")
        .document(device_id)
    )

    session_ref = (
        db.collection("users")
        .document(uid)
        .collection("sessions")
        .document()
    )

    transaction = db.transaction()

    @firestore.transactional
    def reserve_device(transaction):

        device_snapshot = next(transaction.get(device_ref), None)

        if device_snapshot is not None and device_snapshot.exists:
            device_data = device_snapshot.to_dict()

            if device_data.get("activeSessionId"):
                raise ValueError(
                    "The device already has an active session."
                )

        session_data = {
            "sessionType": session_type,
            "deviceId": device_id,
            "status": "preparing",
            "preparedAt": firestore.SERVER_TIMESTAMP,
            "startedAt": None,
            "endedAt": None
        }

        device_data = {
            "deviceId": device_id,
            "status": "ARMING",
            "activeUserId": uid,
            "activeSessionId": session_ref.id,
            "updatedAt": firestore.SERVER_TIMESTAMP
        }

        transaction.set(session_ref, session_data)

        transaction.set(
            device_ref,
            device_data,
            merge=True
        )

    reserve_device(transaction)

    return session_ref.id



def cancel_prepared_session(uid, session_id, reason=None):

    session_ref = (
        db.collection("users")
        .document(uid)
        .collection("sessions")
        .document(session_id)
    )

    transaction = db.transaction()

    @firestore.transactional
    def cancel_session(transaction):

        session_snapshot = next(transaction.get(session_ref), None)

        if session_snapshot is None or not session_snapshot.exists:
            return

        session_data = session_snapshot.to_dict()

        # Cancel only sessions that have not started.
        if session_data.get("status") not in (
            "preparing",
            "ready"
        ):
            return

        device_id = session_data.get("deviceId", "device01")

        device_ref = (
            db.collection("devices")
            .document(device_id)
        )

        device_snapshot = next(transaction.get(device_ref), None)

        transaction.update(
            session_ref,
            {
                "status": "failed",
                "endedAt": firestore.SERVER_TIMESTAMP,
                "failureReason": reason
            }
        )

        if device_snapshot is not None and device_snapshot.exists:

            device_data = device_snapshot.to_dict()

            if device_data.get("activeSessionId") == session_id:

                transaction.set(
                    device_ref,
                    {
                        "status": "STOPPED",
                        "activeUserId": None,
                        "activeSessionId": None,
                        "updatedAt": firestore.SERVER_TIMESTAMP
                    },
                    merge=True
                )

    cancel_session(transaction)



# =====================================
# Get active measurement session
# =====================================

def get_active_session(device_id="device01"):

    device_ref = (
        db.collection("devices")
        .document(device_id)
    )

    device_snapshot = device_ref.get()

    if not device_snapshot.exists:
        return None

    device_data = device_snapshot.to_dict()

    uid = device_data.get("activeUserId")
    session_id = device_data.get("activeSessionId")

    if not uid or not session_id:
        return None

    return {
        "uid": uid,
        "sessionId": session_id,
        "deviceId": device_id,
        "status": device_data.get("status")
    }


# =====================================
# Save processed measurement
# =====================================

def save_measurement(
    uid,
    session_id,
    bpm,
    gsr_conductance_us,
    gsr_change_percent,
    response_level
):

    measurement_data = {
        "timestamp": firestore.SERVER_TIMESTAMP,
        "bpm": bpm,
        "gsrConductanceUs": gsr_conductance_us,
        "gsrChangePercent": gsr_change_percent,
        "physiologicalResponseLevel": response_level
    }

    measurement_ref = (
        db.collection("users")
        .document(uid)
        .collection("sessions")
        .document(session_id)
        .collection("measurements")
        .document()
    )

    measurement_ref.set(measurement_data)

    return measurement_ref.id


# =====================================
# Finish measurement session
# =====================================

def finish_session(uid, session_id):

    session_ref = (
        db.collection("users")
        .document(uid)
        .collection("sessions")
        .document(session_id)
    )

    transaction = db.transaction()

    @firestore.transactional
    def complete_session(transaction):

        session_snapshot = next(transaction.get(session_ref), None)

        if session_snapshot is None or not session_snapshot.exists:
            raise ValueError("Measurement session not found.")

        session_data = session_snapshot.to_dict()

        if session_data.get("status") == "completed":
            return

        if session_data.get("status") not in (
            "measuring",
            "stopping"
        ):
            raise ValueError(
                "The session has not started measuring."
            )

        device_id = session_data.get("deviceId", "device01")

        device_ref = (
            db.collection("devices")
            .document(device_id)
        )

        device_snapshot = next(transaction.get(device_ref), None)

        transaction.update(
            session_ref,
            {
                "status": "completed",
                "endedAt": firestore.SERVER_TIMESTAMP
            }
        )

        if device_snapshot is not None and device_snapshot.exists:

            device_data = device_snapshot.to_dict()

            if device_data.get("activeSessionId") == session_id:

                transaction.set(
                    device_ref,
                    {
                        "status": "STOPPED",
                        "activeUserId": None,
                        "activeSessionId": None,
                        "updatedAt": firestore.SERVER_TIMESTAMP
                    },
                    merge=True
                )

    complete_session(transaction)


# =====================================
# Update device and session status
# =====================================


def update_device_status(device_id, status):

    allowed_statuses = (
        "READY",
        "MEASURING",
        "STOPPING",
        "STOPPED"
    )

    if status not in allowed_statuses:
        raise ValueError("Invalid device status.")

    active_session = get_active_session(device_id)

    if active_session is None:
        return

    uid = active_session["uid"]
    session_id = active_session["sessionId"]

    session_ref = (
        db.collection("users")
        .document(uid)
        .collection("sessions")
        .document(session_id)
    )

    session_snapshot = session_ref.get()

    if session_snapshot is None or not session_snapshot.exists:
        return

    session_data = session_snapshot.to_dict()
    current_session_status = session_data.get("status")

    # ESP32 confirms that the session is prepared
    if status == "READY":

        if current_session_status == "preparing":

            session_ref.update({
                "status": "ready"
            })

            db.collection("devices").document(device_id).update({
                "status": "READY",
                "updatedAt": firestore.SERVER_TIMESTAMP
            })

        elif current_session_status == "ready":

            db.collection("devices").document(device_id).update({
                "status": "READY",
                "updatedAt": firestore.SERVER_TIMESTAMP
            })

    # Device confirms that measurement has started
    elif status == "MEASURING":

        if current_session_status not in ("ready", "measuring"):
            return

        update_data = {
            "status": "measuring"
        }

        if current_session_status == "ready":
            update_data["startedAt"] = firestore.SERVER_TIMESTAMP

        session_ref.update(update_data)

        db.collection("devices").document(device_id).update({
            "status": "MEASURING",
            "updatedAt": firestore.SERVER_TIMESTAMP
        })

    # Dashboard requested measurement stop
    elif status == "STOPPING":

        if current_session_status != "measuring":
            return

        session_ref.update({
            "status": "stopping"
        })

        db.collection("devices").document(device_id).update({
            "status": "STOPPING",
            "updatedAt": firestore.SERVER_TIMESTAMP
        })

    # ESP32 confirms that measurement has stopped
    
    # ESP32 confirms that measurement has stopped
    elif status == "STOPPED":

        if current_session_status in ("measuring", "stopping"):

            finish_session(uid, session_id)

        elif current_session_status in ("preparing", "ready"):

            cancel_prepared_session(
                uid=uid,
                session_id=session_id,
                reason="Device stopped before measurement started."
            )

            
