
from collections import deque

import numpy as np
from scipy.signal import butter, sosfiltfilt, find_peaks


# =====================================
# Signal configuration
# =====================================

PULSE_SAMPLE_RATE = 200
GSR_SAMPLE_RATE = 20

PULSE_WINDOW_SECONDS = 10

GSR_SMOOTHING_SECONDS = 2
GSR_BASELINE_SECONDS = 5

# Experimental response thresholds
LOW_THRESHOLD = 10.0
MODERATE_THRESHOLD = 25.0


# Pulse: last 10 seconds
pulse_buffer = deque(
    maxlen=PULSE_SAMPLE_RATE * PULSE_WINDOW_SECONDS
)

# GSR: last 2 seconds (40 samples)
gsr_buffer = deque(
    maxlen=GSR_SAMPLE_RATE * GSR_SMOOTHING_SECONDS
)

# GSR: first 5 seconds (100 samples)
gsr_baseline_samples = []


# =====================================
# Reset buffers for a new session
# =====================================

def reset_buffers():

    pulse_buffer.clear()
    gsr_buffer.clear()
    gsr_baseline_samples.clear()


# =====================================
# Pulse signal processing
# =====================================

def calculate_bpm(pulse_samples):

    for sample in pulse_samples:
        pulse_buffer.append(sample)

    if len(pulse_buffer) < PULSE_SAMPLE_RATE * 3:
        return None

    signal = np.array(pulse_buffer, dtype=float)

    signal = signal - np.mean(signal)

    sos = butter(
        2,
        [0.5, 4.0],
        btype="bandpass",
        fs=PULSE_SAMPLE_RATE,
        output="sos"
    )

    try:
        filtered_signal = sosfiltfilt(sos, signal)
    except ValueError:
        return None

    signal_std = np.std(filtered_signal)
    prominence = max(signal_std * 0.35, 5)

    peaks, properties = find_peaks(
        filtered_signal,
        distance=int(PULSE_SAMPLE_RATE * 0.35),
        prominence=prominence
    )

    valid_peaks = []

    for peak in peaks:

        if peak >= int(PULSE_SAMPLE_RATE * 0.5):

            if peak < len(filtered_signal) - int(PULSE_SAMPLE_RATE * 0.25):
                valid_peaks.append(peak)

    if len(valid_peaks) < 3:
        return None

    recent_peaks = valid_peaks[-6:]

    intervals = np.diff(recent_peaks)
    intervals_seconds = intervals / PULSE_SAMPLE_RATE

    valid_intervals = []

    for interval in intervals_seconds:

        if 0.35 <= interval <= 1.5:
            valid_intervals.append(interval)

    if len(valid_intervals) < 2:
        return None

    average_interval = np.median(valid_intervals)

    bpm = 60.0 / average_interval

    return round(float(bpm), 1)


# =====================================
# Convert GSR RAW to conductance
# =====================================

def raw_to_microsiemens(gsr_raw):

    # Avoid invalid ADC values
    if gsr_raw <= 10 or gsr_raw >= 4090:
        return None

    # Approximate ESP32 ADC voltage
    v_gpio = (gsr_raw / 4095.0) * 3.3

    # Assumed GSR Click circuit transfer relation
    if v_gpio <= 0 or v_gpio >= 3.3:
        return None

    conductance_us = (
        10.0 * v_gpio / (3.3 - v_gpio)
    )

    return float(conductance_us)


# =====================================
# GSR signal processing
# =====================================


def process_gsr(gsr_samples):

    conductance_samples = []

    # Convert incoming RAW samples
    for sample in gsr_samples:

        gsr_buffer.append(sample)

        conductance = raw_to_microsiemens(sample)

        if conductance is not None:

            conductance_samples.append(conductance)

            # Collect baseline from the first 5 seconds
            if len(gsr_baseline_samples) < (
                GSR_SAMPLE_RATE * GSR_BASELINE_SECONDS
            ):
                gsr_baseline_samples.append(conductance)

    # Check if valid GSR samples exist
    if len(conductance_samples) == 0:

        return {
            "gsrConductanceUs": None,
            "gsrChangePercent": None,
            "physiologicalResponseLevel": "Unavailable"
        }

    # =================================
    # Smooth conductance over 2 seconds
    # =================================

    smoothed_values = []

    for raw_sample in gsr_buffer:

        value = raw_to_microsiemens(raw_sample)

        if value is not None:
            smoothed_values.append(value)

    if len(smoothed_values) == 0:

        return {
            "gsrConductanceUs": None,
            "gsrChangePercent": None,
            "physiologicalResponseLevel": "Unavailable"
        }

    current_conductance = float(np.mean(smoothed_values))

    # =================================
    # Wait for baseline calibration
    # =================================

    if len(gsr_baseline_samples) < (
        GSR_SAMPLE_RATE * GSR_BASELINE_SECONDS
    ):

        return {
            "gsrConductanceUs": round(current_conductance, 2),
            "gsrChangePercent": None,
            "physiologicalResponseLevel": "Calibrating"
        }

    baseline = float(np.mean(gsr_baseline_samples))

    if baseline <= 0:

        return {
            "gsrConductanceUs": round(current_conductance, 2),
            "gsrChangePercent": None,
            "physiologicalResponseLevel": "Unavailable"
        }

    # =================================
    # Calculate percentage change
    # =================================

    change_percent = (
        (current_conductance - baseline) / baseline
    ) * 100.0

    # =================================
    # Determine physiological response
    # =================================

    if change_percent < LOW_THRESHOLD:

        response_level = "Low"

    elif change_percent < MODERATE_THRESHOLD:

        response_level = "Moderate"

    else:

        response_level = "High"

    # =================================
    # Return GSR results
    # =================================

    return {
        "gsrConductanceUs": round(current_conductance, 2),
        "gsrChangePercent": round(change_percent, 2),
        "physiologicalResponseLevel": response_level
    }


# =====================================
# Process one MQTT batch
# =====================================

def process_batch(
    pulse_samples,
    gsr_samples,
    pulse_interval_ms=5,
    gsr_interval_ms=50
):

    if pulse_interval_ms != 5:
        raise ValueError("Unexpected Pulse sampling interval.")

    if gsr_interval_ms != 50:
        raise ValueError("Unexpected GSR sampling interval.")

    if not pulse_samples or not gsr_samples:
        raise ValueError("Empty sensor sample batch.")

    bpm = calculate_bpm(pulse_samples)

    gsr_results = process_gsr(gsr_samples)

    return {
        "bpm": bpm,
        **gsr_results
    }
