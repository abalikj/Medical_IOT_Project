
import { initializeApp } from "firebase/app";

import {
    getAuth
} from "firebase/auth";

import {
    getFirestore
} from "firebase/firestore";

const firebaseConfig = {
  apiKey: "AIzaSyC5V5TD7HU-3NYoRGCFsTO9JFo9x6B4Ffs",
  authDomain: "medical-iot-project.firebaseapp.com",
  projectId: "medical-iot-project",
  storageBucket: "medical-iot-project.firebasestorage.app",
  messagingSenderId: "281239021960",
  appId: "1:281239021960:web:b660ec982dd4506af5b23d"
};

// Initialize Firebase
const app = initializeApp(firebaseConfig);

// Initialize Authentication
export const auth = getAuth(app);

// Initialize Firestore
export const db = getFirestore(app);
