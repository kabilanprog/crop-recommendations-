import os
import sqlite3
from flask import Flask, render_template, request, jsonify, session, g
from werkzeug.utils import secure_filename

# ML Imports
import torch
import torch.nn as nn
from torchvision import models, transforms
from torchvision.models import ResNet18_Weights
from PIL import Image

# TTS
from gtts import gTTS
import uuid
import requests
import re

# ----------------- CONFIG -----------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
ALLOWED_EXT = {'png', 'jpg', 'jpeg'}

app = Flask(__name__, static_folder="static", template_folder="templates")
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 8 * 1024 * 1024
app.secret_key = "supersecret"  # for session

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# ----------------- TRANSLATIONS -----------------
translations = {
    "en": {
        "home": "Home",
        "crop_advisor": "Crop Advisor",
        "disease_check": "Disease Check",
        "ai_assistant": "AI Assistant",
        "voice": "Voice Support",
        "weather": "Weather",
        "description": "Get personalized crop recommendation, disease and expert agricultural advice powered by AI",
        "services": "Services",
        "contact": "Contact"
    },
    "hi": {
        "home": "होम",
        "crop_advisor": "फसल सलाहकार",
        "disease_check": "रोग जाँच",
        "ai_assistant": "एआई सहायक",
        "voice": "वॉयस सहायता",
        "weather": "मौसम",
        "description": "व्यक्तिगत फसल सिफारिश, रोग और विशेषज्ञ कृषि सलाह एआई द्वारा संचालित",
        "services": "सेवाएँ",
        "contact": "संपर्क"
    },
    "ta": {
        "home": "முகப்பு",
        "crop_advisor": "பயிர் ஆலோசகர்",
        "disease_check": "நோய் பரிசோதனை",
        "ai_assistant": "ஏ.ஐ உதவியாளர்",
        "voice": "ஒலி ஆதரவு",
        "weather": "வானிலை",
        "description": "பயிர் பரிந்துரை, நோய் மற்றும் நிபுணர் விவசாய ஆலோசனைகள் எய்ஐ மூலம்",
        "services": "சேவைகள்",
        "contact": "தொடர்பு"
    }
}

@app.before_request
def load_language():
    g.language = session.get("language", "en")
    g.translations = translations.get(g.language, translations["en"])

@app.route('/set_language', methods=['POST'])
def set_language():
    data = request.get_json(force=True)
    lang = data.get("language", "en")
    if lang not in translations:
        lang = "en"
    session["language"] = lang
    return jsonify({"success": True, "language": lang})

# ----------------- DATABASE -----------------
def get_db_connection():
    conn = sqlite3.connect(os.path.join(BASE_DIR, 'database.db'))
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS chat (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL,
            language TEXT,
            message TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS disease_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            result TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS recommendations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            location TEXT,
            soil_type TEXT,
            season TEXT,
            land_size REAL,
            budget REAL,
            experience TEXT,
            crops TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

# ----------------- ML MODEL -----------------
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
weights = ResNet18_Weights.DEFAULT
disease_model = models.resnet18(weights=weights)
disease_model.fc = nn.Linear(disease_model.fc.in_features, 6)
disease_model = disease_model.to(device)
disease_model.eval()

disease_dict = {
    0: ("Healthy", "No treatment needed."),
    1: ("Rice Blast", "Spray Tricyclazole, avoid excessive nitrogen."),
    2: ("Tomato Leaf Curl Virus", "Remove infected plants, control whiteflies."),
    3: ("Potato Late Blight", "Spray Mancozeb/Metalaxyl, avoid waterlogging."),
    4: ("Wheat Rust", "Use resistant varieties, spray Propiconazole."),
    5: ("Maize Leaf Spot", "Rotate crops, spray Azoxystrobin.")
}

transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
])

# ----------------- ROUTES -----------------
@app.route('/')
def index():
    return render_template('index.html', t=g.translations, lang=g.language)

@app.route('/crop_advisor')
def crop_advisor():
    return render_template('crop_advisor.html', t=g.translations, lang=g.language)

@app.route('/disease_check')
def disease_check():
    return render_template('disease_check.html', t=g.translations, lang=g.language)

@app.route('/ai_assistant')
def ai_assistant():
    return render_template('ai_assistant.html', t=g.translations, lang=g.language)

@app.route('/voice')
def voice_page():
    return render_template('voice.html', t=g.translations, lang=g.language)

@app.route('/weather', methods=['GET', 'POST'])
def weather_page():
    weather_data = None
    OPENWEATHER_KEY = "b190a0605344cc4f3af08d0dd473dd25"
    if request.method == 'POST':
        city = request.form.get('city')
        if city:
            url = f"http://api.openweathermap.org/data/2.5/weather?q={city}&appid={OPENWEATHER_KEY}&units=metric"
            res = requests.get(url).json()
            if res.get("cod") == 200:
                weather_data = {
                    "temp": res["main"]["temp"],
                    "feels_like": res["main"]["feels_like"],
                    "humidity": res["main"]["humidity"],
                    "wind": res["wind"]["speed"],
                    "description": res["weather"][0]["description"].title(),
                    "city": res["name"],
                    "country": res["sys"]["country"],
                }
    return render_template("weather.html", weather=weather_data, t=g.translations, lang=g.language)

# ----------------- CROP ADVISOR API -----------------
@app.route('/api/recommend', methods=['POST'])
def api_recommend():
    data = request.get_json(force=True) or {}
    location = data.get('location', '').strip()
    soil_type = data.get('soil_type', '').strip()
    season = data.get('season', '').strip()
    land_size = float(data.get('land_size') or 0)
    budget = float(data.get('budget') or 0)
    experience = data.get('experience', '').strip()

    recommendations = []
    if soil_type.lower() == 'sandy' and season.lower() == 'summer':
        recommendations = ['Millet', 'Groundnut']
    elif soil_type.lower() == 'clay' and season.lower() in ['monsoon', 'rainy']:
        recommendations = ['Rice', 'Soybean']
    else:
        recommendations = ['Wheat', 'Maize']

    if budget and budget < 100:
        recommendations = recommendations[:1]

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        'INSERT INTO recommendations (location, soil_type, season, land_size, budget, experience, crops) VALUES (?,?,?,?,?,?,?)',
        (location, soil_type, season, land_size, budget, experience, ','.join(recommendations))
    )
    conn.commit()
    conn.close()

    return jsonify({'success': True, 'recommendations': recommendations})

# ----------------- DISEASE DETECTION -----------------
@app.route('/api/detect', methods=['POST'])
def api_detect():
    try:
        if 'image' not in request.files:
            return jsonify({'success': False, 'error': 'No file uploaded'}), 400
        f = request.files['image']
        if f.filename == '':
            return jsonify({'success': False, 'error': 'Empty filename'}), 400

        filename = secure_filename(f.filename)
        save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        f.save(save_path)

        img = Image.open(save_path).convert("RGB")
        img_tensor = transform(img).unsqueeze(0).to(device)

        with torch.no_grad():
            outputs = disease_model(img_tensor)
            _, predicted = torch.max(outputs, 1)
            pred_class = predicted.item()

        disease, solution = disease_dict.get(pred_class, ("Unknown", "No solution available."))

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute('INSERT INTO disease_checks (filename, result) VALUES (?,?)', (filename, disease))
        conn.commit()
        conn.close()

        return jsonify({'success': True, 'result': disease, 'solution': solution, 'filename': filename})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ----------------- CHAT & VOICE -----------------
@app.route('/api/chat', methods=['POST'])
def api_chat():
    try:
        data = request.get_json(force=True) or {}
        message = data.get('message', '').strip()
        language = data.get('language', 'english')

        if not message:
            return jsonify({'success': False, 'error': 'No message received'})

        message_lower = message.lower()
        reply = "I received your message: " + message

        if message_lower in ["hi", "hello"]:
            reply = "Hello! How can I help you today?"
        elif "weather" in message_lower:
            reply = "You can check the weather in the Weather section above."
        elif "crop" in message_lower:
            soil_type = "sandy" if "sandy" in message_lower else "clay" if "clay" in message_lower else "loamy"
            season = "summer" if "summer" in message_lower else "monsoon" if "monsoon" in message_lower else "winter"
            budget = 0
            budget_match = re.search(r'\b\d+\b', message_lower)
            if budget_match:
                budget = int(budget_match.group())

            recommendations = []
            if soil_type.lower() == 'sandy' and season.lower() == 'summer':
                recommendations = ['Millet', 'Groundnut']
            elif soil_type.lower() == 'clay' and season.lower() in ['monsoon', 'rainy']:
                recommendations = ['Rice', 'Soybean']
            else:
                recommendations = ['Wheat', 'Maize']

            if budget and budget < 100:
                recommendations = recommendations[:1]

            reply = f"Based on your info, I recommend: {', '.join(recommendations)}."

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            'INSERT INTO chat (role, language, message) VALUES (?,?,?)',
            ("bot", language, reply)
        )
        conn.commit()
        conn.close()

        return jsonify({'success': True, 'reply': reply})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/voice', methods=['POST'])
def api_voice():
    try:
        data = request.get_json(force=True) or {}
        message = data.get('text', '').strip()
        language = data.get('language', 'english')

        if not message:
            return jsonify({'success': False, 'error': 'No voice input received'})

        message_lower = message.lower()
        reply = "I received your voice message: " + message

        if message_lower in ["hi", "hello"]:
            reply = "Hello! How can I help you today?"
        elif "weather" in message_lower:
            reply = "You can check the weather in the Weather section above."
        elif "crop" in message_lower:
            soil_type = "sandy" if "sandy" in message_lower else "clay" if "clay" in message_lower else "loamy"
            season = "summer" if "summer" in message_lower else "monsoon" if "monsoon" in message_lower else "winter"
            budget = 0
            budget_match = re.search(r'\b\d+\b', message_lower)
            if budget_match:
                budget = int(budget_match.group())

            recommendations = []
            if soil_type.lower() == 'sandy' and season.lower() == 'summer':
                recommendations = ['Millet', 'Groundnut']
            elif soil_type.lower() == 'clay' and season.lower() in ['monsoon', 'rainy']:
                recommendations = ['Rice', 'Soybean']
            else:
                recommendations = ['Wheat', 'Maize']

            if budget and budget < 100:
                recommendations = recommendations[:1]

            reply = f"Based on your info, I recommend: {', '.join(recommendations)}."
        elif "bye" in message_lower:
            reply = "Goodbye! Have a nice day!"

        return jsonify({'success': True, 'reply': reply})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

# ----------------- TTS -----------------
@app.route('/api/tts', methods=['POST'])
def api_tts():
    try:
        data = request.get_json(force=True) or {}
        text = data.get('text', '')
        language = data.get('language', 'english')

        if not text:
            return jsonify({'success': False, 'error': 'No text provided'})

        lang_code = 'en'
        if language.lower() == 'hindi':
            lang_code = 'hi'
        elif language.lower() == 'tamil':
            lang_code = 'ta'

        tts = gTTS(text=text, lang=lang_code)
        filename = f"{uuid.uuid4().hex}.mp3"
        save_path = os.path.join(UPLOAD_FOLDER, filename)
        tts.save(save_path)

        return jsonify({'success': True, 'audio_file': f'/static/uploads/{filename}'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

# ----------------- MAIN -----------------
if __name__ == '__main__':
    init_db()
    app.run(debug=True)
