# IoT-Based Remote Monitoring and Analysis of Physiological Parameters

PhysioSense is an IoT-based system designed for remote acquisition, processing, visualization, and monitoring of physiological parameters, including heart rate (BPM) and electrodermal activity (GSR).

The system combines an ESP32-based device, cloud communication, signal processing, and a web application to enable users to conduct measurement sessions and review their measurement history remotely.

## Features

- Real-time data collection from heart rate and GSR sensors.
- Wireless communication using MQTT.
- Remote measurement session control.
- Signal processing and analysis using Python.
- User authentication.
- Cloud storage of measurement sessions and results using Firebase Cloud Firestore.
- Web dashboard with graphs and statistics.
- Historical measurement review.
- Remote access through an internet connection.


## Live Web Application

The PhysioSense web application is deployed and accessible online:

[Open Web Application](https://medical-iot-project.web.app)

Users can access the application through a web browser, authenticate, manage measurement sessions, monitor physiological parameters, and review historical measurement data.

Note: Access to measurement data and session management requires user authentication. The ESP32 device and backend services must also be available for live measurements.

## System Architecture

The system consists of four main layers:

1. **Hardware Layer** – ESP32 and physiological sensors.
2. **Communication Layer** – EMQX Cloud MQTT broker.
3. **Backend Layer** – FastAPI service for data handling and signal processing.
4. **Cloud and Application Layer** – Firebase Authentication, Cloud Firestore, and web frontend.

## Hardware Components

- ESP32 development board
- Pulse Sensor
- GSR sensor
- OLED display (SSD1306, 128×64)
- Red and green LEDs
- Push button
- Breadboard and jumper wires

## Technologies Used

| Component  | Technologies |
| ------------- | ------------- |
| Firmware  | C++, Arduino Framework  |
| Development Environment  | Visual Studio Code, PlatformIO  |
| Embedded Communication | Wi-Fi, MQTT, TLS |
| MQTT Broker | EMQX Cloud |
| Backend | Python, FastAPI |
| MQTT Client Library | PubSubClient, Paho MQTT |
| Signal Processing | NumPy, Scipy | 
| Database | Firebase Cloud Firestore |
| Authentication | Firebase Authentication |
| Frontend | HTML, CSS, JavaScript |
| Frontend Hosting | Firebase Hosting
| Backend Hosting | Render web services |

## Sensor data collection

The ESP32 collects sensor readings using the following sampling intervals:

**Pulse Sensor:** 200 Hz (one sample every 5 ms).

**GSR Sensor:** 20 Hz (one sample every 50 ms).

The collected samples are grouped into batches containing 100 pulse samples and 10 GSR samples before being transmitted to the backend.

## MQTT Communication

The system uses three MQTT topics:

**iot/device01/sensors**

**iot/device01/status**

**iot/device01/cmd**

The measurement session is managed through three commands:
- ARM – Authorizes and prepares a measurement session.
- START – Starts data acquisition.
- STOP – Stops the measurement and ends the active session.

## Local Setup and Monitoring

For local testing, the backend communicates with the ESP32 through MQTT using the Paho MQTT client, while the frontend runs locally using Vite.

### 1. Start the Backend

From the project root, open a terminal and activate the Python virtual environment:

```powershell
.\.backend_env\Scripts\Activate.ps1
```

Start the FastAPI server:

```bash
uvicorn backend.main:app --reload
```

### 2. Start the MQTT Client

Open a separate terminal, activate the virtual environment, and run:

```powershell
.\.backend_env\Scripts\Activate.ps1
python backend/mqtt_client.py
```

### 3. Start the Frontend

Open another terminal and run:

```bash
cd frontend
npm install
npm run dev
```

### Local Device Monitoring

When connected to a computer, the ESP32 can be monitored through the PlatformIO Serial Monitor, which displays sensor readings, MQTT connection status, received commands, and measurement state changes. The physical button also provides local interaction with the device.

## Signal Processing and Analysis

The backend processes the collected physiological signals.

### Pulse Signal Processing

- Band-pass filtering to reduce noise.
- Peak detection.
- Heart rate calculation in beats per minute (BPM).
### GSR Signal Processing
- Signal smoothing.
- Baseline determination.
- Calculation of percentage changes relative to the baseline.
- The web application displays statistical indicators and visualizations, allowing users to observe changes throughout a measurement session and review previous sessions.

## Web Application

The web application provides:

- User registration and login.
- Measurement session preparation and control.
- Current measurement values.
- BPM and GSR graphs.
- Measurement statistics.
- Historical session overview.

Firebase Authentication manages user identity, while Cloud Firestore stores session data and measurements separately for each user.

## Deployment

The project uses cloud services to provide remote access:

- **EMQX Cloud** – MQTT message broker.
- **Render** – Backend hosting.
- **Firebase Hosting** – Frontend hosting.
- **Cloud Firestore** – Cloud database.
This architecture allows the web application to communicate with the backend and access measurement data over the internet, without requiring the user to be connected to the same local Wi-Fi network as the ESP32.

## Project Limitations

PhysioSense is an educational and experimental IoT prototype. It is intended for monitoring and observing physiological signal changes and is not designed or validated for medical diagnosis or clinical use.

## Future Improvements

- Calibration of the GSR measurement circuit.
- Comparison of BPM measurements with a reference device.
- Improved signal filtering and peak detection.
- Additional signal quality indicators.
- Improved handling of network interruptions.
- Support for multiple physical measurement devices.
- Machine Learning-based analysis: Development and training of machine learning models using collected physiological data to explore patterns and support more advanced signal analysis.
  

---

**PhysioSense**  
An IoT project integrating embedded systems, cloud technologies, wireless communication, and physiological signal processing.

