document.addEventListener('DOMContentLoaded', () => {
    const statusPanel = document.getElementById('main-status-panel');
    const driverState = document.getElementById('driver-state');
    const statusIcon = document.getElementById('status-icon');
    const alertPanel = document.getElementById('alert-trigger');
    const alarmSound = document.getElementById('alarm-sound');
    const cameraToggleBtn = document.getElementById('camera-toggle');

    // We need user interaction to play audio in most modern browsers.
    function initAudio() {
        alarmSound.play().then(() => {
            alarmSound.pause();
            alarmSound.currentTime = 0;
            console.log("Audio Unlocked successfully!");
        }).catch(e => console.log('Audio init blocked', e));

        // Remove listeners after trying
        document.body.removeEventListener('click', initAudio);
        cameraToggleBtn.removeEventListener('click', initAudio);
    }

    document.body.addEventListener('click', initAudio);
    cameraToggleBtn.addEventListener('click', initAudio);

    // Handle Camera Toggle
    cameraToggleBtn.addEventListener('click', async () => {
        try {
            const res = await fetch('/toggle_camera', { method: 'POST' });
            const data = await res.json();

            if (data.camera_active) {
                cameraToggleBtn.classList.remove('off');
                cameraToggleBtn.innerHTML = '<i class="fa-solid fa-video"></i> Camera';
            } else {
                cameraToggleBtn.classList.add('off');
                cameraToggleBtn.innerHTML = '<i class="fa-solid fa-video-slash"></i> Camera Off';
            }
        } catch (e) {
            console.error(e);
        }
    });

    // Function to poll status from the backend
    async function checkStatus() {
        try {
            const response = await fetch('/status');
            const data = await response.json();

            updateUI(data.status, data.alarm, data.confidence);
        } catch (error) {
            console.error("Error fetching status:", error);
        }
    }

    function clearStatusClasses() {
        statusPanel.classList.remove('drowsy', 'warning', 'missing');
    }

    let lastRecordTime = 0;
    const RECORD_COOLDOWN = 10000; // 10 seconds cooldown

    async function recordEvent(statusStr) {
        const now = Date.now();
        if (now - lastRecordTime > RECORD_COOLDOWN) {
            lastRecordTime = now;
            try {
                await fetch('/record_event', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({ status: statusStr })
                });
            } catch (e) {
                console.error("Failed to record event", e);
            }
        }
    }

    function updateUI(status, isAlarmActive, confidence) {
        // Handle "YAWNING" warning string specifically
        let isYawning = status.includes("YAWNING");
        let isMissing = status.includes("Missing");

        if (isAlarmActive || isYawning || isMissing) {

            // YAWNING (Take a Break)
            if (isYawning) {
                clearStatusClasses();
                statusPanel.classList.add('warning');
                driverState.innerText = "YAWNING!";
                statusIcon.innerHTML = '<i class="fa-solid fa-mug-hot"></i>';

                alertPanel.style.display = 'block';
                alertPanel.innerHTML = '<i class="fa-solid fa-mug-hot fa-bounce"></i><h2>TAKE A BREAK!</h2><p>You are yawning frequently. Please drink some water or take a rest.</p>';
            }
            // FACE MISSING (Not looking at road / camera)
            else if (isMissing) {
                clearStatusClasses();
                statusPanel.classList.add('missing');
                driverState.innerText = "FACE MISSING";
                statusIcon.innerHTML = '<i class="fa-solid fa-user-slash"></i>';

                alertPanel.style.display = 'block';
                alertPanel.innerHTML = '<i class="fa-solid fa-user-slash fa-fade"></i><h2>DRIVER NOT FOUND</h2><p>Please fix your seating position so the camera can see your face.</p>';

                if (alarmSound.paused) {
                    let playPromise = alarmSound.play();
                    if (playPromise !== undefined) {
                        playPromise.catch(e => console.log("Browser blocked audio.", e));
                    }
                }
            }
            // ALARM (Drowsy / Distracted)
            else {
                clearStatusClasses();
                statusPanel.classList.add('drowsy');
                let recordedStatus = status.includes("Distracted") ? "Distracted" : "Drowsy";
                driverState.innerText = "DROWSY / DISTRACTED";
                statusIcon.innerHTML = '<i class="fa-solid fa-triangle-exclamation"></i>';

                alertPanel.style.display = 'block';
                alertPanel.innerHTML = '<i class="fa-solid fa-triangle-exclamation fa-beat-fade"></i><h2>DANGER: DROWSY!</h2><p>Please focus on the road or pull over immediately.</p>';

                recordEvent(recordedStatus);

                // Always try to play alarm sound ONLY if it's currently a danger alarm
                if (alarmSound.paused) {
                    let playPromise = alarmSound.play();
                    if (playPromise !== undefined) {
                        playPromise.catch(e => console.log("Browser blocked audio.", e));
                    }
                }
            }
        } else {
            // Normal State
            clearStatusClasses();
            driverState.innerText = "AWAKE";
            statusIcon.innerHTML = '<i class="fa-solid fa-check-circle"></i>';
            alertPanel.style.display = 'none';

            // Always stop alarm if not active
            if (!alarmSound.paused) {
                alarmSound.pause();
                alarmSound.currentTime = 0;
            }
        }
    }

    // Poll every 500ms
    setInterval(checkStatus, 500);
});
