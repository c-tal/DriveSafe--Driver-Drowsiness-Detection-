from flask import Flask, render_template, Response, jsonify, request, redirect, url_for, flash
import cv2
import numpy as np
import threading
from src.drowsiness_detector import DrowsinessDetector
import os
from werkzeug.utils import secure_filename
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_bcrypt import Bcrypt
from datetime import datetime
from functools import wraps

app = Flask(__name__)
app.config['SECRET_KEY'] = 'drowsiness_secret_key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///drowsiness_monitor.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# Database Models
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(20), unique=True, nullable=False)
    password = db.Column(db.String(60), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    records = db.relationship('Record', backref='user', lazy=True)

class Record(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    status = db.Column(db.String(20), nullable=False)
    timestamp = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

class Note(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    author = db.Column(db.String(20), nullable=False)
    timestamp = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            flash('You do not have permission to access the admin panel.', 'danger')
            return redirect(url_for('home'))
        return f(*args, **kwargs)
    return decorated_function

# Initialize detector
detector = DrowsinessDetector()
camera = cv2.VideoCapture(0)
camera_active = True

current_status = "Awake"
alarm_active = False
current_confidence = 0.0

def generate_frames():
    global current_status, alarm_active, current_confidence, camera, camera_active
    while True:
        if not camera_active:
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(frame, "CAMERA OFF", (180, 240), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 3)
            ret, buffer = cv2.imencode('.jpg', frame)
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
            import time
            time.sleep(0.5)
            continue
            
        if camera is None or not camera.isOpened():
            camera = cv2.VideoCapture(0)

        success, frame = camera.read()
        if not success:
            break
        else:
            frame, current_status, alarm_active, current_confidence = detector.process_frame(frame)
            
            ret, buffer = cv2.imencode('.jpg', frame)
            frame = buffer.tobytes()
            
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')

# Routes
@app.route('/')
def home():
    if current_user.is_authenticated:
        records = Record.query.filter_by(user_id=current_user.id).order_by(Record.timestamp.desc()).limit(10).all()
        notes = Note.query.filter_by(author=current_user.username).order_by(Note.timestamp.desc()).all()
    else:
        records = []
        notes = []
    return render_template('home.html', records=records, notes=notes)

@app.route('/monitor')
@login_required
def monitor():
    return render_template('index.html')

@app.route('/admin')
@admin_required
def admin_panel():
    users = User.query.all()
    records = Record.query.order_by(Record.timestamp.desc()).all()
    return render_template('admin.html', users=users, records=records)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        if User.query.filter_by(username=username).first():
            flash('Username already exists. Please choose a different one.', 'danger')
        else:
            hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
            
            # Make the first registered user an admin
            is_first_user = User.query.first() is None
            
            user = User(username=username, password=hashed_password, is_admin=is_first_user)
            db.session.add(user)
            db.session.commit()
            
            if is_first_user:
                flash('Your account has been created with Admin privileges! You can now log in.', 'success')
            else:
                flash('Your account has been created! You are now able to log in.', 'success')
                
            return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user and bcrypt.check_password_hash(user.password, password):
            login_user(user, remember=True)
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('home'))
        else:
            flash('Login Unsuccessful. Please check username and password', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('home'))

@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    if request.method == 'POST':
        username = request.form.get('username')
        new_password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user:
            hashed_password = bcrypt.generate_password_hash(new_password).decode('utf-8')
            user.password = hashed_password
            db.session.commit()
            flash('Your password has been reset! You can now log in.', 'success')
            return redirect(url_for('login'))
        else:
            flash('Username not found.', 'danger')
    return render_template('forgot_password.html')

@app.route('/add_note', methods=['POST'])
@login_required
def add_note():
    content = request.form.get('content')
    if content:
        info = Note(content=content, author=current_user.username)
        db.session.add(info)
        db.session.commit()
        flash('Note added successfully!', 'success')
    return redirect(url_for('home'))

@app.route('/delete_note/<int:note_id>', methods=['POST'])
@login_required
def delete_note(note_id):
    note = Note.query.get_or_404(note_id)
    if note.author == current_user.username:
        db.session.delete(note)
        db.session.commit()
        flash('Note deleted.', 'success')
    return redirect(url_for('home'))

@app.route('/update_note/<int:note_id>', methods=['POST'])
@login_required
def update_note(note_id):
    note = Note.query.get_or_404(note_id)
    content = request.form.get('content')
    if note.author == current_user.username and content:
        note.content = content
        db.session.commit()
        flash('Note updated.', 'success')
    return redirect(url_for('home'))

@app.route('/record_event', methods=['POST'])
@login_required
def record_event():
    data = request.json
    status = data.get('status')
    if status in ['Drowsy', 'Distracted']:
        record = Record(status=status, user=current_user)
        db.session.add(record)
        db.session.commit()
        return jsonify({'status': 'success'})
    return jsonify({'status': 'ignored'})

@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/status')
def status():
    global current_status, alarm_active, current_confidence
    return jsonify({
        'status': current_status,
        'alarm': alarm_active,
        'confidence': current_confidence
    })

@app.route('/toggle_camera', methods=['POST'])
def toggle_camera():
    global camera_active, camera
    camera_active = not camera_active
    if not camera_active and camera is not None:
        camera.release()
        camera = None
    return jsonify({'status': 'success', 'camera_active': camera_active})

if __name__ == '__main__':
    predictor_path = "models/shape_predictor_68_face_landmarks.dat"
    if not os.path.exists(predictor_path):
        print("Note: shape_predictor_68_face_landmarks.dat not found. The app will use fallback face detection.")
        
    with app.app_context():
        db.create_all()

    app.run(host='0.0.0.0', port=5000, debug=True, threaded=True)
