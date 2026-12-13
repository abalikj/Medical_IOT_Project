
import json
import threading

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

DEVICE_ID = "device01"

SENSORS_TOPIC = "iot/device01/sensors"
STATUS_TOPIC = "iot/device01/status"

last_device_status = None

# Prevent simultaneous processing of messages.
processing_lock = threading.Lock()


# =====================================
# Main message handler
# =====================================

def handle_device_message(topic, payload):

    global last_device_status

    with processing_lock:

        # Convert incoming payload to text.
        if isinstance(payload, bytes):
            payload = payload.decode("utf-8")

        # Parse JSON sensor messages.
        if topic == SENSORS_TOPIC:

            if isinstance(payload, dict):
                data = payload
            else:
                data = json.loads(payload)
            if not isinstance(data, dict):
                raise ValueError("Invalid sensor message format.")

        # =================================
        # Device status
        # =================================

        elif topic == STATUS_TOPIC:

            if not isinstance(payload, str):
                raise ValueError("Invalid device status payload.")

            device_status = payload.strip().upper()

            allowed_statuses = [
                "READY",
                "MEASURING",
                "STOPPED"
            ]

            if device_status not in allowed_statuses:
                raise ValueError(
                    "Unknown device status: " + device_status
                )

            print("\nDevice status:", device_status)

            active_session = get_active_session(DEVICE_ID)

            if active_session is None:
                return {
                    "message": "No prepared session. Status ignored."
                }

            update_device_status(
                DEVICE_ID,
                device_status
            )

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

            return {
                "message": "Device status processed.",
                "deviceStatus": device_status
            }

        else:
            raise ValueError("Unknown MQTT topic: " + topic)

        # =================================
        # Sensor measurements
        # =================================

        device_id = data.get("deviceId")

        if device_id != DEVICE_ID:
            raise ValueError("Unknown device: " + str(device_id))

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
            return {
                "message": "No active session. Sensor data ignored."
            }

        if active_session["status"] != "MEASURING":
            return {
                "message": "Device is not measuring. Data ignored."
            }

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

        measurement_id = save_measurement(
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

        return {
            "message": "Sensor batch processed successfully.",
            "sessionId": active_session["sessionId"],
            "measurementId": measurement_id,
            "results": results
        }
