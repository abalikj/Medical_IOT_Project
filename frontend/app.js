
import { auth, db } from "./firebase.js";

import {
    createUserWithEmailAndPassword,
    signInWithEmailAndPassword,
    updateProfile,
    onAuthStateChanged,
    signOut
} from "firebase/auth";

import {
    doc,
    setDoc,
    serverTimestamp,
    onSnapshot,
    collection,
    query,
    orderBy,
    limit,
    getDoc,
    getDocs
} from "firebase/firestore";

// =====================================
// HTML elements
// =====================================

const loginForm = document.getElementById("login-form");
const registerForm = document.getElementById("register-form");
const authContainer = document.getElementById("auth-container");
const dashboard = document.getElementById("dashboard");
const userName = document.getElementById("user-name");
const logoutButton = document.getElementById("logout-button");
const message = document.getElementById("message");

const startButton = document.getElementById("start-session");
const stopButton = document.getElementById("stop-session");
const sessionType = document.getElementById("session-type");
const sessionStatus = document.getElementById("session-status");

const deviceStatusText = document.getElementById("device-status");
const deviceIndicator = document.getElementById("device-indicator");

const bpmValue = document.getElementById("bpm-value");
const gsrValue = document.getElementById("gsr-value");
const gsrChange = document.getElementById("gsr-change");
const responseLevel = document.getElementById("response-level");
const historyContainer = document.getElementById("history-container");

// Session details elements
const sessionDetails = document.getElementById("session-details");
const closeDetailsButton = document.getElementById("close-session-details");

const detailSessionType = document.getElementById("detail-session-type");
const detailSessionDate = document.getElementById("detail-session-date");
const detailSessionDuration = document.getElementById("detail-session-duration");
const detailSessionStatus = document.getElementById("detail-session-status");

const averageBpm = document.getElementById("average-bpm");
const minimumBpm = document.getElementById("minimum-bpm");
const maximumBpm = document.getElementById("maximum-bpm");

const bpmChart = document.getElementById("bpm-chart");
const detailsMessage = document.getElementById("details-message");

// GSR analysis elements
const averageGsr = document.getElementById("average-gsr");
const averageGsrChange = document.getElementById("average-gsr-change");

const lowCount = document.getElementById("low-count");
const moderateCount = document.getElementById("moderate-count");
const highCount = document.getElementById("high-count");

const lowBar = document.getElementById("low-bar");
const moderateBar = document.getElementById("moderate-bar");
const highBar = document.getElementById("high-bar");

const gsrMeasurementCount =
    document.getElementById("gsr-measurement-count");

// Combined physiological response elements
const combinedBpmArrow = document.getElementById("combined-bpm-arrow");
const combinedBpmStatus = document.getElementById("combined-bpm-status");
const combinedGsrArrow = document.getElementById("combined-gsr-arrow");
const combinedGsrStatus = document.getElementById("combined-gsr-status");
const combinedResponseTitle =
    document.getElementById("combined-response-title");
const combinedResponseDescription =
    document.getElementById("combined-response-description");

// =====================================
// Configuration and application state
// =====================================

const API_BASE_URL =
    import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
const DEVICE_ID = "device01";

let currentUser = null;
let currentSessionId = null;
let currentSessionStatus = null;
let currentDeviceStatus = null;

let unsubscribeDevice = null;
let unsubscribeSession = null;
let unsubscribeMeasurements = null;
let unsubscribeHistory = null;

let requestInProgress = false;

// =====================================
// General helpers
// =====================================

function showMessage(text, type) {
    message.textContent = text;

    if (type === "success") {
        message.style.color = "#168b65";
    } else {
        message.style.color = "#d9534f";
    }
}

function setSessionStatus(text) {
    sessionStatus.textContent = text;
}

function setDeviceDisplay(status) {
    currentDeviceStatus = status;

    if (status === "READY") {
        deviceStatusText.textContent = "Device is ready";
        deviceIndicator.textContent = "Ready";
        deviceIndicator.classList.remove("disconnected");
        deviceIndicator.classList.add("connected");
    }
    else if (status === "MEASURING") {
        deviceStatusText.textContent = "Measurement in progress";
        deviceIndicator.textContent = "Measuring";
        deviceIndicator.classList.remove("disconnected");
        deviceIndicator.classList.add("connected");
    }
    else if (status === "STOPPING") {
        deviceStatusText.textContent = "Stopping measurement";
        deviceIndicator.textContent = "Stopping";
        deviceIndicator.classList.remove("disconnected");
        deviceIndicator.classList.add("connected");
    }
    else if (status === "ARMING") {
        deviceStatusText.textContent = "Preparing device";
        deviceIndicator.textContent = "Preparing";
        deviceIndicator.classList.remove("disconnected");
        deviceIndicator.classList.add("connected");
    }
    else {
        deviceStatusText.textContent = "Waiting for device connection";
        deviceIndicator.textContent = "Disconnected";
        deviceIndicator.classList.remove("connected");
        deviceIndicator.classList.add("disconnected");
    }
}

function setButtons() {
    if (requestInProgress) {
        startButton.disabled = true;
        stopButton.disabled = true;
        return;
    }

    if (!currentSessionId) {
        startButton.disabled = false;
        startButton.innerHTML = '<i class="fa-solid fa-play"></i> Start Measurement';
        stopButton.disabled = true;
        return;
    }

    if (currentSessionStatus === "preparing" ||
        currentSessionStatus === "ARMING") {
        startButton.disabled = true;
        startButton.textContent = "Preparing Device...";
        stopButton.disabled = true;
        return;
    }

    if (currentSessionStatus === "ready" ||
        currentDeviceStatus === "READY") {
        startButton.disabled = false;
        startButton.innerHTML = '<i class="fa-solid fa-play"></i> Start Measurement';
        stopButton.disabled = false;
        return;
    }

    if (currentSessionStatus === "measuring" ||
        currentSessionStatus === "stopping" ||
        currentDeviceStatus === "MEASURING" ||
        currentDeviceStatus === "STOPPING") {
        startButton.disabled = true;
        startButton.textContent = "Measurement Running";
        stopButton.disabled = false;
        return;
    }

    startButton.disabled = false;
    startButton.innerHTML = '<i class="fa-solid fa-play"></i> Start Measurement';
    stopButton.disabled = true;
}

function getErrorMessage(errorCode) {
    if (errorCode === "auth/email-already-in-use") {
        return "This email address is already registered.";
    }

    if (errorCode === "auth/invalid-email") {
        return "Please enter a valid email address.";
    }

    if (errorCode === "auth/weak-password") {
        return "Password must contain at least 6 characters.";
    }

    if (errorCode === "auth/invalid-credential" ||
        errorCode === "auth/user-not-found" ||
        errorCode === "auth/wrong-password") {
        return "Incorrect email or password.";
    }

    return "Something went wrong. Please try again.";
}

function clearSubscriptions() {
    if (unsubscribeDevice) {
        unsubscribeDevice();
        unsubscribeDevice = null;
    }

    if (unsubscribeSession) {
        unsubscribeSession();
        unsubscribeSession = null;
    }

    if (unsubscribeMeasurements) {
        unsubscribeMeasurements();
        unsubscribeMeasurements = null;
    }

    if (unsubscribeHistory) {
        unsubscribeHistory();
        unsubscribeHistory = null;
    }
}

function resetDashboard() {
    currentSessionId = null;
    currentSessionStatus = null;
    currentDeviceStatus = null;

    setDeviceDisplay(null);
    setSessionStatus("Not started");

    bpmValue.textContent = "--";
    gsrValue.textContent = "--";
    gsrChange.textContent = "--";
    responseLevel.textContent = "Waiting";

    setButtons();
}

async function apiRequest(endpoint, method, body) {
    if (!currentUser) {
        throw new Error("Please sign in again.");
    }

    const token = await currentUser.getIdToken();

    const options = {
        method: method,
        headers: {
            "Authorization": "Bearer " + token
        }
    };

    if (body !== null && body !== undefined) {
        options.headers["Content-Type"] = "application/json";
        options.body = body;
    }

    const response = await fetch(API_BASE_URL + endpoint, options);

    let responseData = {};

    try {
        responseData = await response.json();
    } catch (error) {
        responseData = {};
    }

    if (!response.ok) {
        throw new Error(
            responseData.detail || "Backend request failed (" + response.status + ")."
        );
    }

    return responseData;
}

// =====================================
// Registration
// =====================================

registerForm.addEventListener("submit", async function(event) {
    event.preventDefault();

    const fullName = document.getElementById("register-name").value;
    const email = document.getElementById("register-email").value;
    const password = document.getElementById("register-password").value;

    try {
        showMessage("Creating your account...", "success");

        const userCredential =
            await createUserWithEmailAndPassword(auth, email, password);

        const user = userCredential.user;

        await updateProfile(user, {
            displayName: fullName
        });

        await setDoc(doc(db, "users", user.uid), {
            displayName: fullName,
            email: email,
            createdAt: serverTimestamp()
        });

        showMessage("Account created successfully!", "success");
        registerForm.reset();

    } catch (error) {
        console.error("Registration error:", error);
        showMessage(getErrorMessage(error.code), "error");
    }
});

// =====================================
// Login
// =====================================

loginForm.addEventListener("submit", async function(event) {
    event.preventDefault();

    const email = document.getElementById("login-email").value;
    const password = document.getElementById("login-password").value;

    try {
        showMessage("Signing in...", "success");

        await signInWithEmailAndPassword(auth, email, password);
        loginForm.reset();

    } catch (error) {
        console.error("Login error:", error);
        showMessage(getErrorMessage(error.code), "error");
    }
});

// =====================================
// Logout
// =====================================

logoutButton.addEventListener("click", async function() {
    try {
        clearSubscriptions();
        await signOut(auth);
    } catch (error) {
        console.error("Logout error:", error);
    }
});

// =====================================
// Device and session listeners
// =====================================

function listenToSession(sessionId) {
    if (unsubscribeSession) {
        unsubscribeSession();
        unsubscribeSession = null;
    }

    if (unsubscribeMeasurements) {
        unsubscribeMeasurements();
        unsubscribeMeasurements = null;
    }

    if (!currentUser || !sessionId) {
        return;
    }

    const sessionRef = doc(
        db,
        "users",
        currentUser.uid,
        "sessions",
        sessionId
    );

    unsubscribeSession = onSnapshot(sessionRef, function(snapshot) {
        if (!snapshot.exists()) {
            currentSessionId = null;
            currentSessionStatus = null;
            setSessionStatus("Not started");
            setButtons();
            return;
        }

        const data = snapshot.data();

        currentSessionId = sessionId;
        currentSessionStatus = data.status;

        setSessionStatus(data.status || "Unknown");
        setButtons();

        if (data.status === "completed") {
            currentSessionId = null;
            currentSessionStatus = null;
            setSessionStatus("Completed");
            setButtons();
        }
        else if (data.status === "failed") {
            currentSessionId = null;
            currentSessionStatus = null;
            setSessionStatus("Cancelled / Failed");
            setButtons();
        }
    }, function(error) {
        console.error("Session listener error:", error);
    });

    const measurementsRef = collection(
        db,
        "users",
        currentUser.uid,
        "sessions",
        sessionId,
        "measurements"
    );

    const latestMeasurementsQuery = query(
        measurementsRef,
        orderBy("timestamp", "desc"),
        limit(1)
    );

    unsubscribeMeasurements = onSnapshot(
        latestMeasurementsQuery,
        function(snapshot) {
            if (snapshot.empty) {
                return;
            }

            const measurement = snapshot.docs[0].data();

            if (measurement.bpm !== null &&
                measurement.bpm !== undefined) {
                bpmValue.textContent = measurement.bpm;
            }

            if (measurement.gsrConductanceUs !== null &&
                measurement.gsrConductanceUs !== undefined) {
                gsrValue.textContent =
                    Number(measurement.gsrConductanceUs).toFixed(2);
            }

            if (measurement.gsrChangePercent !== null &&
                measurement.gsrChangePercent !== undefined) {
                gsrChange.textContent =
                    Number(measurement.gsrChangePercent).toFixed(1);
            }

            responseLevel.textContent =
                measurement.physiologicalResponseLevel || "Unavailable";
        },
        function(error) {
            console.error("Measurement listener error:", error);
        }
    );
}

function listenToDevice() {
    const deviceRef = doc(db, "devices", DEVICE_ID);

    unsubscribeDevice = onSnapshot(deviceRef, function(snapshot) {
        if (!snapshot.exists()) {
            setDeviceDisplay(null);
            currentSessionId = null;
            currentSessionStatus = null;
            setSessionStatus("Not started");
            setButtons();
            return;
        }

        const device = snapshot.data();

        setDeviceDisplay(device.status || null);

        if (device.activeUserId === currentUser.uid &&
            device.activeSessionId) {

            if (currentSessionId !== device.activeSessionId) {
                currentSessionId = device.activeSessionId;
                currentSessionStatus = "preparing";
                setSessionStatus("Preparing");
                listenToSession(currentSessionId);
            }

            setButtons();
        }
        else if (!device.activeSessionId) {
            if (currentSessionId) {
                currentSessionId = null;
                currentSessionStatus = null;

                if (unsubscribeSession) {
                    unsubscribeSession();
                    unsubscribeSession = null;
                }

                if (unsubscribeMeasurements) {
                    unsubscribeMeasurements();
                    unsubscribeMeasurements = null;
                }

                setSessionStatus("Not started");
                setButtons();
            }
        }
        else {
            setButtons();
        }
    }, function(error) {
        console.error("Device listener error:", error);
        setDeviceDisplay(null);
    });
}

// =====================================
// Measurement history and session details
// =====================================

function formatDate(timestamp) {

    if (!timestamp || typeof timestamp.toDate !== "function") {
        return "Date unavailable";
    }

    return timestamp.toDate().toLocaleString();
}

function formatDuration(startTimestamp, endTimestamp) {

    if (!startTimestamp || !endTimestamp ||
        typeof startTimestamp.toDate !== "function" ||
        typeof endTimestamp.toDate !== "function") {

        return "Unavailable";
    }

    const start = startTimestamp.toDate();
    const end = endTimestamp.toDate();

    let seconds = Math.floor((end - start) / 1000);

    if (seconds < 0) {
        return "Unavailable";
    }

    const minutes = Math.floor(seconds / 60);
    seconds = seconds % 60;

    return minutes + " min " + seconds + " sec";
}

function getSessionTypeLabel(type) {

    if (type === "REST") {
        return "Rest";
    }

    if (type === "AFTER_ACTIVITY") {
        return "After Physical Activity";
    }

    if (type === "MENTAL_TASK") {
        return "Mental Task";
    }

    if (type === "RECOVERY") {
        return "Recovery";
    }

    return type || "Unknown";
}

function escapeHtml(value) {

    return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

// =====================================
// Load measurement history
// =====================================

function listenToHistory() {

    const sessionsRef = collection(
        db,
        "users",
        currentUser.uid,
        "sessions"
    );

    const sessionsQuery = query(
        sessionsRef,
        orderBy("preparedAt", "desc"),
        limit(20)
    );

    unsubscribeHistory = onSnapshot(sessionsQuery, function(snapshot) {

        if (snapshot.empty) {

            historyContainer.innerHTML =
                '<p class="empty-history">No measurement sessions available yet.</p>';

            return;
        }

        let historyHtml = "";

        snapshot.forEach(function(sessionDocument) {

            const session = sessionDocument.data();

            const type = escapeHtml(
                getSessionTypeLabel(session.sessionType)
            );

            const status = escapeHtml(session.status || "Unknown");

            const date = escapeHtml(
                formatDate(session.startedAt || session.preparedAt)
            );

            const duration = escapeHtml(
                formatDuration(session.startedAt, session.endedAt)
            );

            let statusClass = "other";

            if (session.status === "completed") {
                statusClass = "completed";
            }
            else if (session.status === "failed") {
                statusClass = "failed";
            }

            historyHtml +=
                '<button type="button" class="history-item" data-session-id="' +
                    escapeHtml(sessionDocument.id) + '">' +

                    '<div class="history-item-main">' +
                        '<strong>' + type + '</strong>' +
                        '<p><i class="fa-regular fa-calendar"></i> ' +
                            date +
                        '</p>' +
                    '</div>' +

                    '<div class="history-item-duration">' +
                        '<span class="history-detail-label">Duration</span>' +
                        '<strong>' + duration + '</strong>' +
                    '</div>' +

                    '<span class="history-status ' + statusClass + '">' +
                        status +
                    '</span>' +

                '</button>';
        });

        historyContainer.innerHTML = historyHtml;

        const historyItems = historyContainer.getElementsByClassName(
            "history-item"
        );

        for (let i = 0; i < historyItems.length; i++) {

            historyItems[i].addEventListener("click", function() {

                const selectedSessionId = this.getAttribute("data-session-id");

                openSessionDetails(selectedSessionId);

            });
        }

    }, function(error) {

        console.error("History listener error:", error);

        historyContainer.innerHTML =
            '<p class="empty-history">Could not load measurement history.</p>';
    });
}

// =====================================
// Open selected session details
// =====================================

async function openSessionDetails(sessionId) {

    if (!currentUser || !sessionId) {
        return;
    }

    historyContainer.parentElement.classList.add("hidden");
    sessionDetails.classList.remove("hidden");

    detailsMessage.textContent = "Loading session details...";

    detailSessionType.textContent = "--";
    detailSessionDate.textContent = "--";
    detailSessionDuration.textContent = "--";
    detailSessionStatus.textContent = "--";

    averageBpm.textContent = "--";
    minimumBpm.textContent = "--";
    maximumBpm.textContent = "--";

    // Reset GSR statistics for the selected session
    displayGsrAnalysis({
        conductance: [],
        change: [],
        low: 0,
        moderate: 0,
        high: 0
    });

    // Reset combined response
    displayCombinedResponse([], []);

    drawBpmChart([]);

    try {

        // Get selected session document

        const sessionRef = doc(
            db,
            "users",
            currentUser.uid,
            "sessions",
            sessionId
        );

        const sessionSnapshot = await getDoc(sessionRef);

        if (!sessionSnapshot.exists()) {
            throw new Error("Session could not be found.");
        }

        const session = sessionSnapshot.data();

        // Display session information

        detailSessionType.textContent =
            getSessionTypeLabel(session.sessionType);

        detailSessionDate.textContent =
            formatDate(session.startedAt || session.preparedAt);

        detailSessionDuration.textContent =
            formatDuration(session.startedAt, session.endedAt);

        detailSessionStatus.textContent =
            session.status || "Unknown";


        // Get measurements belonging to this session

        const measurementsRef = collection(
            db,
            "users",
            currentUser.uid,
            "sessions",
            sessionId,
            "measurements"
        );

        const measurementsQuery = query(
            measurementsRef,
            orderBy("timestamp", "asc")
        );

        const measurementsSnapshot = await getDocs(measurementsQuery);

        const bpmData = [];

        // GSR values and response-level counters for this session
        const gsrData = {
            conductance: [],
            change: [],
            low: 0,
            moderate: 0,
            high: 0
        };

        measurementsSnapshot.forEach(function(measurementDocument) {

            const measurement = measurementDocument.data();

            // Collect valid BPM values
            if (typeof measurement.bpm === "number" &&
                Number.isFinite(measurement.bpm)) {

                bpmData.push({
                    bpm: measurement.bpm,
                    timestamp: measurement.timestamp
                });
            }

            // Collect valid GSR conductance values
            if (typeof measurement.gsrConductanceUs === "number" &&
                Number.isFinite(measurement.gsrConductanceUs)) {

                gsrData.conductance.push(measurement.gsrConductanceUs);
            }

            // Collect valid GSR percentage changes
            if (typeof measurement.gsrChangePercent === "number" &&
                Number.isFinite(measurement.gsrChangePercent)) {

                gsrData.change.push(measurement.gsrChangePercent);
            }

            // Count only classified response levels
            if (measurement.physiologicalResponseLevel === "Low") {
                gsrData.low++;
            }
            else if (measurement.physiologicalResponseLevel === "Moderate") {
                gsrData.moderate++;
            }
            else if (measurement.physiologicalResponseLevel === "High") {
                gsrData.high++;
            }
        });

        // Display GSR analysis independently of BPM availability
        displayGsrAnalysis(gsrData);

        // Compare the beginning and end of the session
        // using BPM values and GSR changes relative to baseline.
        displayCombinedResponse(bpmData, gsrData.change);


        // Calculate BPM statistics

        if (bpmData.length === 0) {

            averageBpm.textContent = "--";
            minimumBpm.textContent = "--";
            maximumBpm.textContent = "--";

            detailsMessage.textContent =
                "No valid heart rate measurements are available for this session.";

            drawBpmChart([]);

            return;
        }

        let totalBpm = 0;
        let minBpm = bpmData[0].bpm;
        let maxBpm = bpmData[0].bpm;

        for (let i = 0; i < bpmData.length; i++) {

            totalBpm += bpmData[i].bpm;

            if (bpmData[i].bpm < minBpm) {
                minBpm = bpmData[i].bpm;
            }

            if (bpmData[i].bpm > maxBpm) {
                maxBpm = bpmData[i].bpm;
            }
        }

        const avgBpm = totalBpm / bpmData.length;

        averageBpm.textContent = avgBpm.toFixed(1);
        minimumBpm.textContent = minBpm.toFixed(1);
        maximumBpm.textContent = maxBpm.toFixed(1);

        detailsMessage.textContent =
            bpmData.length + " valid BPM measurements loaded.";

        drawBpmChart(bpmData);

    }
    catch (error) {

        console.error("Session details error:", error);

        detailsMessage.textContent =
            "Could not load session details: " + error.message;
    }
}


// =====================================
// Display GSR analysis
// =====================================

function displayGsrAnalysis(gsrData) {

    // Average conductance
    if (averageGsr) {

        if (gsrData.conductance.length > 0) {

            let totalConductance = 0;

            for (let i = 0; i < gsrData.conductance.length; i++) {
                totalConductance += gsrData.conductance[i];
            }

            const avgConductance =
                totalConductance / gsrData.conductance.length;

            averageGsr.textContent = avgConductance.toFixed(2);
        }
        else {
            averageGsr.textContent = "--";
        }
    }

    // Average percentage change
    if (averageGsrChange) {

        if (gsrData.change.length > 0) {

            let totalChange = 0;

            for (let i = 0; i < gsrData.change.length; i++) {
                totalChange += gsrData.change[i];
            }

            const avgChange = totalChange / gsrData.change.length;

            averageGsrChange.textContent = avgChange.toFixed(2);
        }
        else {
            averageGsrChange.textContent = "--";
        }
    }

    // Count classified measurements
    const totalClassified =
        gsrData.low + gsrData.moderate + gsrData.high;

    if (totalClassified === 0) {

        if (lowCount) {
            lowCount.textContent = "0 measurements · 0%";
        }
        if (moderateCount) {
            moderateCount.textContent = "0 measurements · 0%";
        }
        if (highCount) {
            highCount.textContent = "0 measurements · 0%";
        }

        if (lowBar) {
            lowBar.style.width = "0%";
        }
        if (moderateBar) {
            moderateBar.style.width = "0%";
        }
        if (highBar) {
            highBar.style.width = "0%";
        }

        if (gsrMeasurementCount) {
            gsrMeasurementCount.textContent =
                "No classified GSR measurements available.";
        }

        return;
    }

    // Calculate percentages
    const lowPercent = (gsrData.low / totalClassified) * 100;
    const moderatePercent = (gsrData.moderate / totalClassified) * 100;
    const highPercent = (gsrData.high / totalClassified) * 100;

    // Display counts and percentages
    if (lowCount) {
        lowCount.textContent =
            gsrData.low + " measurements · " + lowPercent.toFixed(1) + "%";
    }

    if (moderateCount) {
        moderateCount.textContent =
            gsrData.moderate + " measurements · " +
            moderatePercent.toFixed(1) + "%";
    }

    if (highCount) {
        highCount.textContent =
            gsrData.high + " measurements · " + highPercent.toFixed(1) + "%";
    }

    // Update distribution bars
    if (lowBar) {
        lowBar.style.width = lowPercent + "%";
    }

    if (moderateBar) {
        moderateBar.style.width = moderatePercent + "%";
    }

    if (highBar) {
        highBar.style.width = highPercent + "%";
    }

    if (gsrMeasurementCount) {
        gsrMeasurementCount.textContent =
            totalClassified + " classified GSR measurements";
    }
}


// =====================================
// Combined physiological response
// =====================================

function calculateAverage(values, startIndex, endIndex) {

    if (!values || endIndex <= startIndex) {
        return null;
    }

    let total = 0;
    let count = 0;

    for (let i = startIndex; i < endIndex; i++) {
        if (typeof values[i] === "number" && Number.isFinite(values[i])) {
            total += values[i];
            count++;
        }
    }

    if (count === 0) {
        return null;
    }

    return total / count;
}


function setCombinedDirection(arrowElement, statusElement, direction, label) {

    if (!arrowElement || !statusElement) {
        return;
    }

    arrowElement.textContent = direction;
    statusElement.textContent = label;

    arrowElement.style.color = "#168f80";

    if (direction === "↑") {
        arrowElement.style.color = "#c87970";
    }
    else if (direction === "↓") {
        arrowElement.style.color = "#568fbd";
    }
}


function displayCombinedResponse(bpmData, gsrChanges) {

    // Reset the combined response display
    setCombinedDirection(
        combinedBpmArrow,
        combinedBpmStatus,
        "→",
        "Not available"
    );

    setCombinedDirection(
        combinedGsrArrow,
        combinedGsrStatus,
        "→",
        "Not available"
    );

    if (combinedResponseTitle) {
        combinedResponseTitle.textContent = "Combined response unavailable";
    }

    if (combinedResponseDescription) {
        combinedResponseDescription.textContent =
            "More valid BPM and GSR measurements are needed to compare both parameters.";
    }

    let bpmDirection = null;
    let gsrDirection = null;

    // Compare the first and last 20% of valid BPM measurements.
    // At least two valid measurements are required.
    if (bpmData && bpmData.length >= 2) {

        const segmentSize = Math.max(1, Math.ceil(bpmData.length * 0.2));
        const firstBpmValues = [];
        const lastBpmValues = [];

        for (let i = 0; i < segmentSize; i++) {
            firstBpmValues.push(bpmData[i].bpm);
            lastBpmValues.push(bpmData[bpmData.length - segmentSize + i].bpm);
        }

        const baselineBpm = calculateAverage(
            firstBpmValues,
            0,
            firstBpmValues.length
        );

        const recentBpm = calculateAverage(
            lastBpmValues,
            0,
            lastBpmValues.length
        );

        if (baselineBpm !== null && recentBpm !== null && baselineBpm > 0) {

            const bpmDifferencePercent =
                ((recentBpm - baselineBpm) / baselineBpm) * 100;

            if (bpmDifferencePercent > 5) {
                bpmDirection = "up";
                setCombinedDirection(
                    combinedBpmArrow,
                    combinedBpmStatus,
                    "↑",
                    "Increased"
                );
            }
            else if (bpmDifferencePercent < -5) {
                bpmDirection = "down";
                setCombinedDirection(
                    combinedBpmArrow,
                    combinedBpmStatus,
                    "↓",
                    "Decreased"
                );
            }
            else {
                bpmDirection = "stable";
                setCombinedDirection(
                    combinedBpmArrow,
                    combinedBpmStatus,
                    "→",
                    "Stable"
                );
            }
        }
    }

    // GSR change is already calculated by the backend relative to
    // the initial GSR baseline. Use the final 20% of valid changes.
    if (gsrChanges && gsrChanges.length > 0) {

        const segmentSize = Math.max(1, Math.ceil(gsrChanges.length * 0.2));
        const recentGsrChange = calculateAverage(
            gsrChanges,
            gsrChanges.length - segmentSize,
            gsrChanges.length
        );

        if (recentGsrChange !== null) {

            if (recentGsrChange > 5) {
                gsrDirection = "up";
                setCombinedDirection(
                    combinedGsrArrow,
                    combinedGsrStatus,
                    "↑",
                    "Increased"
                );
            }
            else if (recentGsrChange < -5) {
                gsrDirection = "down";
                setCombinedDirection(
                    combinedGsrArrow,
                    combinedGsrStatus,
                    "↓",
                    "Decreased"
                );
            }
            else {
                gsrDirection = "stable";
                setCombinedDirection(
                    combinedGsrArrow,
                    combinedGsrStatus,
                    "→",
                    "Stable"
                );
            }
        }
    }

    // Show a combined interpretation only when both signals are available.
    if (bpmDirection === null || gsrDirection === null) {
        if (combinedResponseTitle) {
            combinedResponseTitle.textContent = "Combined response unavailable";
        }

        if (combinedResponseDescription) {
            combinedResponseDescription.textContent =
                "A comparison requires valid BPM measurements and GSR changes relative to baseline.";
        }

        return;
    }

    if (combinedResponseTitle && combinedResponseDescription) {

        if (bpmDirection === "up" && gsrDirection === "up") {
            combinedResponseTitle.textContent = "Both parameters increased";
            combinedResponseDescription.textContent =
                "Heart rate and skin conductance both increased compared to their reference values, indicating increased physiological activity.";
        }
        else if (bpmDirection === "down" && gsrDirection === "down") {
            combinedResponseTitle.textContent = "Both parameters decreased";
            combinedResponseDescription.textContent =
                "Heart rate and skin conductance both decreased compared to their reference values.";
        }
        else if (bpmDirection === "stable" && gsrDirection === "stable") {
            combinedResponseTitle.textContent = "Stable response";
            combinedResponseDescription.textContent =
                "Both measured parameters remained relatively stable compared to their reference values.";
        }
        else if (bpmDirection === "up" && gsrDirection === "down") {
            combinedResponseTitle.textContent = "Different response patterns";
            combinedResponseDescription.textContent =
                "Heart rate increased while skin conductance decreased.";
        }
        else if (bpmDirection === "down" && gsrDirection === "up") {
            combinedResponseTitle.textContent = "Different response patterns";
            combinedResponseDescription.textContent =
                "Heart rate decreased while skin conductance increased.";
        }
        else if (bpmDirection === "up" || gsrDirection === "up") {
            combinedResponseTitle.textContent = "One parameter increased";
            combinedResponseDescription.textContent =
                "One measured parameter increased while the other remained relatively stable.";
        }
        else if (bpmDirection === "down" || gsrDirection === "down") {
            combinedResponseTitle.textContent = "One parameter decreased";
            combinedResponseDescription.textContent =
                "One measured parameter decreased while the other remained relatively stable.";
        }
    }
}

// =====================================
// Draw BPM chart using Canvas
// =====================================

function drawBpmChart(bpmData) {

    if (!bpmChart) {
        return;
    }

    const context = bpmChart.getContext("2d");

    const width = bpmChart.clientWidth || 700;
    const height = 340;

    const pixelRatio = window.devicePixelRatio || 1;

    bpmChart.width = width * pixelRatio;
    bpmChart.height = height * pixelRatio;

    bpmChart.style.height = height + "px";

    context.setTransform(
        pixelRatio,
        0,
        0,
        pixelRatio,
        0,
        0
    );

    context.clearRect(0, 0, width, height);

    if (bpmData.length === 0) {

        context.fillStyle = "#718b80";
        context.font = "14px DM Sans";
        context.textAlign = "center";

        context.fillText(
            "No BPM data available",
            width / 2,
            height / 2
        );

        return;
    }

    const paddingLeft = 55;
    const paddingRight = 25;
    const paddingTop = 25;
    const paddingBottom = 55;

    const chartWidth = width - paddingLeft - paddingRight;
    const chartHeight = height - paddingTop - paddingBottom;

    // Convert Firestore timestamps to milliseconds

    const points = [];

    for (let i = 0; i < bpmData.length; i++) {

        let timeValue = i;

        if (bpmData[i].timestamp &&
            typeof bpmData[i].timestamp.toDate === "function") {

            timeValue = bpmData[i].timestamp.toDate().getTime();
        }
        else if (bpmData[i].timestamp instanceof Date) {

            timeValue = bpmData[i].timestamp.getTime();
        }
        else if (typeof bpmData[i].timestamp === "number") {

            timeValue = bpmData[i].timestamp;
        }

        points.push({
            bpm: bpmData[i].bpm,
            time: timeValue
        });
    }

    // Find minimum and maximum time

    let minTime = points[0].time;
    let maxTime = points[0].time;

    let minValue = points[0].bpm;
    let maxValue = points[0].bpm;

    for (let i = 0; i < points.length; i++) {

        if (points[i].time < minTime) {
            minTime = points[i].time;
        }

        if (points[i].time > maxTime) {
            maxTime = points[i].time;
        }

        if (points[i].bpm < minValue) {
            minValue = points[i].bpm;
        }

        if (points[i].bpm > maxValue) {
            maxValue = points[i].bpm;
        }
    }

    // If timestamps are missing or identical, use measurement order

    let useTimeAxis = maxTime > minTime;

    if (!useTimeAxis) {

        minTime = 0;
        maxTime = points.length - 1;
    }

    // Calculate chart boundaries

    if (minValue === maxValue) {
        minValue = minValue - 5;
        maxValue = maxValue + 5;
    }
    else {
        minValue = Math.floor(minValue - 5);
        maxValue = Math.ceil(maxValue + 5);
    }

    const valueRange = maxValue - minValue;

    // Calculate X and Y positions

    for (let i = 0; i < points.length; i++) {

        let xValue = points[i].time;

        if (!useTimeAxis) {
            xValue = i;
        }

        points[i].x = paddingLeft +
            ((xValue - minTime) / (maxTime - minTime || 1)) * chartWidth;

        points[i].y = paddingTop +
            ((maxValue - points[i].bpm) / valueRange) * chartHeight;
    }

    // Draw horizontal grid lines and BPM labels

    context.strokeStyle = "#d5e5dc";
    context.lineWidth = 1;

    context.fillStyle = "#718b80";
    context.font = "11px DM Sans";
    context.textAlign = "right";

    for (let i = 0; i <= 4; i++) {

        const y = paddingTop + (chartHeight / 4) * i;

        context.beginPath();
        context.moveTo(paddingLeft, y);
        context.lineTo(width - paddingRight, y);
        context.stroke();

        const label = Math.round(
            maxValue - (valueRange / 4) * i
        );

        context.fillText(
            label,
            paddingLeft - 10,
            y + 4
        );
    }

    // Draw filled area below the BPM line

    if (points.length > 1) {

        const gradient = context.createLinearGradient(
            0,
            paddingTop,
            0,
            paddingTop + chartHeight
        );

        gradient.addColorStop(0, "rgba(34, 166, 139, 0.28)");
        gradient.addColorStop(1, "rgba(34, 166, 139, 0.02)");

        context.beginPath();

        context.moveTo(points[0].x, paddingTop + chartHeight);

        for (let i = 0; i < points.length; i++) {
            context.lineTo(points[i].x, points[i].y);
        }

        context.lineTo(
            points[points.length - 1].x,
            paddingTop + chartHeight
        );

        context.closePath();

        context.fillStyle = gradient;
        context.fill();
    }

    // Draw BPM line

    context.beginPath();

    context.strokeStyle = "#159f8a";
    context.lineWidth = 3;
    context.lineJoin = "round";
    context.lineCap = "round";

    for (let i = 0; i < points.length; i++) {

        if (i === 0) {
            context.moveTo(points[i].x, points[i].y);
        }
        else {
            context.lineTo(points[i].x, points[i].y);
        }
    }

    context.stroke();

    // Draw measurement points

    for (let i = 0; i < points.length; i++) {

        context.beginPath();
        context.arc(points[i].x, points[i].y, 3.5, 0, Math.PI * 2);

        context.fillStyle = "#159f8a";
        context.fill();

        context.strokeStyle = "#edf6f1";
        context.lineWidth = 1.5;
        context.stroke();
    }

    // Draw real timestamps on X axis

    context.fillStyle = "#718b80";
    context.font = "10px DM Sans";
    context.textAlign = "center";

    const labelIndexes = [0];

    if (points.length > 2) {
        labelIndexes.push(Math.floor((points.length - 1) / 2));
    }

    if (points.length > 1) {
        labelIndexes.push(points.length - 1);
    }

    for (let i = 0; i < labelIndexes.length; i++) {

        const pointIndex = labelIndexes[i];
        let label = "Measurement " + (pointIndex + 1);

        if (useTimeAxis) {

            const date = new Date(points[pointIndex].time);

            label = date.toLocaleTimeString([], {
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
                hour12: false
            });
        }

        context.fillText(
            label,
            points[pointIndex].x,
            height - 20
        );
    }

    // Axis title

    context.fillStyle = "#527467";
    context.font = "11px DM Sans";
    context.textAlign = "center";

    context.fillText(
        "Time",
        paddingLeft + chartWidth / 2,
        height - 3
    );

    // Vertical axis title

    context.save();

    context.translate(14, paddingTop + chartHeight / 2);
    context.rotate(-Math.PI / 2);

    context.fillText("Heart Rate (BPM)", 0, 0);

    context.restore();
}


// =====================================
// Close session details
// =====================================

closeDetailsButton.addEventListener("click", function() {

    sessionDetails.classList.add("hidden");
    historyContainer.parentElement.classList.remove("hidden");

});


// =====================================
// Prepare or start measurement
// =====================================

startButton.addEventListener("click", async function() {
    if (requestInProgress || !currentUser) {
        return;
    }

    requestInProgress = true;
    setButtons();

    try {
        // First click: reserve device and send ARM.
        if (!currentSessionId) {
            setSessionStatus("Preparing device...");

            const selectedType = sessionType.value;

            const requestBody =
                '{"sessionType":"' + selectedType + '"}';

            const result = await apiRequest(
                "/sessions/prepare",
                "POST",
                requestBody
            );

            currentSessionId = result.sessionId;
            currentSessionStatus = "preparing";

            setSessionStatus("Preparing");

            showMessage(
                "Preparation command sent. Waiting for device READY confirmation.",
                "success"
            );

            listenToSession(currentSessionId);
        }

        // Second click: device is READY, send START.
        else if (currentSessionStatus === "ready" ||
                 currentDeviceStatus === "READY") {

            await apiRequest(
                "/sessions/start",
                "POST",
                null
            );

            setSessionStatus("Starting...");

            showMessage(
                "Measurement start command sent.",
                "success"
            );
        }

        else {
            showMessage(
                "The device is not ready yet. Wait for READY confirmation.",
                "error"
            );
        }

    } catch (error) {
        console.error("Start / prepare error:", error);
        showMessage(error.message, "error");
    }

    requestInProgress = false;
    setButtons();
});


// =====================================
// Stop or cancel measurement
// =====================================

stopButton.addEventListener("click", async function() {
    if (requestInProgress || !currentUser || !currentSessionId) {
        return;
    }

    requestInProgress = true;
    setButtons();

    try {
        const result = await apiRequest(
            "/sessions/stop",
            "POST",
            null
        );

        setSessionStatus(result.status || "Stopping");

        showMessage(
            result.message || "Stop command sent.",
            "success"
        );

    } catch (error) {
        console.error("Stop error:", error);
        showMessage(error.message, "error");
    }

    requestInProgress = false;
    setButtons();
});


// =====================================
// Authentication state
// =====================================

onAuthStateChanged(auth, function(user) {
    clearSubscriptions();
    resetDashboard();

    if (user) {
        currentUser = user;

        authContainer.classList.add("hidden");

        document.getElementsByClassName("intro-section")[0]
            .classList.add("hidden");

        dashboard.classList.remove("hidden");

        userName.textContent = "Welcome, " +
            (user.displayName || user.email);

        console.log("User logged in:", user.uid);

        listenToDevice();
        listenToHistory();

    } else {
        currentUser = null;

        dashboard.classList.add("hidden");

        authContainer.classList.remove("hidden");

        document.getElementsByClassName("intro-section")[0]
            .classList.remove("hidden");

        userName.textContent = "Welcome!";

        console.log("No user is logged in.");
    }
});
