// ========================================
// FITNESS TRACKER - LIVE STEP COUNTER
// ========================================

// Get HTML elements
const video = document.getElementById("camera");
const countDisplay = document.getElementById("liveSteps");
const startButton = document.getElementById("startTracking");
const stopButton = document.getElementById("stoptracking");
const trackingStatusElement =
    document.getElementById("trackingStatus");

// Step tracking variables
let steps = 0;
let previousLeftUp = false;
let previousRightUp = false;
let lastStepTime = 0;

let poseDetector = null;
let cameraStream = null;
let animationId = null;
let processing = false;
let tracking = false;

// Minimum delay between counted steps
const STEP_DELAY = 350;

// ========================================
// UPDATE STEP COUNTER
// ========================================

function updateSteps() {
    countDisplay.textContent = steps;
}

// ========================================
// CHECK LANDMARK VISIBILITY
// ========================================

function isVisible(point) {
    return point && (point.visibility ?? 1) > 0.5;
}

// ========================================
// DETECT STEPS USING POSE LANDMARKS
// ========================================

function detectSteps(results) {

    if (!results.poseLandmarks) {
        trackingStatusElement.textContent =
            "Body not detected. Stand where the camera can see you.";
        return;
    }

    const landmarks = results.poseLandmarks;

    // Left leg landmarks
    const leftHip = landmarks[23];
    const leftKnee = landmarks[25];

    // Right leg landmarks
    const rightHip = landmarks[24];
    const rightKnee = landmarks[26];

    // Check visibility
    const leftVisible =
        isVisible(leftHip) && isVisible(leftKnee);

    const rightVisible =
        isVisible(rightHip) && isVisible(rightKnee);

    if (!leftVisible || !rightVisible) {
        trackingStatusElement.textContent =
            "Please keep both legs visible.";
        return;
    }

    // Detect raised knees
    // In camera coordinates, smaller y means higher position.

    const leftUp =
        leftKnee.y < leftHip.y + 0.10;

    const rightUp =
        rightKnee.y < rightHip.y + 0.10;

    const currentTime = Date.now();

    // Detect a new left knee lift
    if (
        leftUp &&
        !previousLeftUp &&
        currentTime - lastStepTime > STEP_DELAY
    ) {
        steps++;
        lastStepTime = currentTime;
        updateSteps();
    }

    // Detect a new right knee lift
    else if (
        rightUp &&
        !previousRightUp &&
        currentTime - lastStepTime > STEP_DELAY
    ) {
        steps++;
        lastStepTime = currentTime;
        updateSteps();
    }

    // Remember previous knee positions
    previousLeftUp = leftUp;
    previousRightUp = rightUp;

    trackingStatusElement.textContent =
        "Tracking active. Keep marching!";
}

// ========================================
// START CAMERA AND POSE DETECTION
// ========================================

async function startTracking() {

    if (tracking) return;

    try {

        startButton.disabled = true;

        trackingStatusElement.textContent =
            "Starting camera...";

        // Request camera permission
        cameraStream =
            await navigator.mediaDevices.getUserMedia({
                video: {
                    width: 640,
                    height: 480,
                    facingMode: "user"
                },
                audio: false
            });

        // Display camera
        video.srcObject = cameraStream;

        await video.play();

        // Check MediaPipe library
        if (typeof Pose === "undefined") {
            throw new Error(
                "MediaPipe not loaded. Check your internet connection."
            );
        }

        // Initialize Pose detector
        poseDetector = new Pose({
            locateFile: function(file) {
                return `https://cdn.jsdelivr.net/npm/@mediapipe/pose/${file}`;
            }
        });

        // Configure pose detection
        poseDetector.setOptions({
            modelComplexity: 1,
            smoothLandmarks: true,
            enableSegmentation: false,
            minDetectionConfidence: 0.5,
            minTrackingConfidence: 0.5
        });

        // Receive pose detection results
        poseDetector.onResults(detectSteps);

        // Reset counter
        steps = 0;
        previousLeftUp = false;
        previousRightUp = false;
        lastStepTime = 0;

        updateSteps();

        tracking = true;

        trackingStatusElement.textContent =
            "Camera started. Stand back and march in place.";
            // ====================================
        // PROCESS CAMERA FRAMES
        // ====================================

        async function processFrame() {

            if (!tracking) return;

            if (
                video.readyState >= 2 &&
                !processing &&
                poseDetector
            ) {

                processing = true;

                try {

                    await poseDetector.send({
                        image: video
                    });

                } catch (error) {
                    console.error(
                        "Pose detection error:",
                        error
                    );

                    trackingStatusElement.textContent =
                        "Pose detection failed: " + error.message;

                } finally {
                    processing = false;
                }
            }

            if (tracking) {
                animationId =
                    requestAnimationFrame(processFrame);
            }
        }

        processFrame();

    } catch (error) {
        console.error("Tracking error:", error);

        trackingStatusElement.textContent =
            "Error: " + error.message;

        if (cameraStream) {
            cameraStream.getTracks().forEach(track => track.stop());
            cameraStream = null;
        }

        video.srcObject = null;
        startButton.disabled = false;
        tracking = false;
    }
}

// ========================================
// START BUTTON EVENT
// ========================================
startButton.addEventListener(
    "click",
    startTracking
);