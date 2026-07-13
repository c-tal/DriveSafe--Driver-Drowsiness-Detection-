import cv2
import numpy as np
import dlib
from imutils import face_utils
from scipy.spatial import distance as dist
import pickle

class DrowsinessDetector:
    def __init__(self, model_path="models/drowsiness_ml_model.pkl"):
        print("Initializing Classical ML System...")
        self.detector = dlib.get_frontal_face_detector()
        self.predictor = dlib.shape_predictor("models/shape_predictor_68_face_landmarks.dat")
        
        # Load Classical ML Model (Random Forest / SVM)
        print(f"Loading Machine Learning Model from {model_path}...")
        with open(model_path, 'rb') as f:
            self.model = pickle.load(f)
            
        (self.lStart, self.lEnd) = face_utils.FACIAL_LANDMARKS_IDXS["left_eye"]
        (self.rStart, self.rEnd) = face_utils.FACIAL_LANDMARKS_IDXS["right_eye"]
        
        self.closed_frames = 0
        self.missing_frames = 0
        self.alarm_on = False
        self.consecutive_frames_threshold = 5

    def eye_aspect_ratio(self, eye):
        A = dist.euclidean(eye[1], eye[5])
        B = dist.euclidean(eye[2], eye[4])
        C = dist.euclidean(eye[0], eye[3])
        ear = (A + B) / (2.0 * C)
        return ear

    def process_frame(self, frame):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        rects = self.detector(gray, 0)
        
        status = "Awake"
        eyes_detected = False

        if len(rects) == 0:
            self.missing_frames += 1
            if self.missing_frames >= 10:
                self.alarm_on = True
                return frame, "Face Missing", True, 0.0
            return frame, "Awake", False, 0.0
            
        self.missing_frames = 0
            
        for rect in rects:
            shape = self.predictor(gray, rect)
            shape = face_utils.shape_to_np(shape)

            leftEye = shape[self.lStart:self.lEnd]
            rightEye = shape[self.rStart:self.rEnd]
            
            leftEAR = self.eye_aspect_ratio(leftEye)
            rightEAR = self.eye_aspect_ratio(rightEye)
            
            # Average EAR across both eyes
            ear = (leftEAR + rightEAR) / 2.0
            
            # Draw facial landmarks around the eyes for visual verification
            leftEyeHull = cv2.convexHull(leftEye)
            rightEyeHull = cv2.convexHull(rightEye)
            cv2.drawContours(frame, [leftEyeHull], -1, (0, 255, 0), 1)
            cv2.drawContours(frame, [rightEyeHull], -1, (0, 255, 0), 1)

            eyes_detected = True
            
            # Use Classical Machine Learning model to predict state based off EAR math
            # Model outputs 1 for Awake, 0 for Drowsy
            prediction = self.model.predict([[ear]])[0]
            
            # The Random Forest is lightweight, we can also query the exact probabilities if needed
            probs = self.model.predict_proba([[ear]])[0]
            confidence = probs[1] * 100.0 # Confidence of being Awake (Class 1)

            print(f"Classical ML Output -> EAR Math: {ear:.3f} | Predicted Class: [{int(prediction)}] | Open Prob: {confidence:.1f}%")

            if prediction == 0: # ML predicted Drowsy
                self.closed_frames += 1
                if self.closed_frames >= self.consecutive_frames_threshold:
                    self.alarm_on = True
                    status = "DROWSY"
                else:
                    status = f"Closing... ({self.closed_frames}/{self.consecutive_frames_threshold})"
            else:
                self.closed_frames = 0
                self.alarm_on = False
                        
        if not eyes_detected:
            self.closed_frames = 0
            self.alarm_on = False
            self.missing_frames += 1
            if self.missing_frames >= 10:
                self.alarm_on = True
                return frame, "Face Missing", True, 0.0
            return frame, "Awake", False, 0.0
            
        return frame, status, self.alarm_on, 100.0
