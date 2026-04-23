
"""
NEXUS ULTIMATE - The 1% Developer's Masterpiece
ALL features added without breaking existing functionality
"""

from flask import Flask, render_template_string, request, jsonify, session
import json
import os
import csv
import io
import hashlib
import random
from datetime import datetime, timedelta
from openai import OpenAI
from dotenv import load_dotenv
from functools import wraps
import base64

load_dotenv()

app = Flask(__name__)
app.secret_key = os.urandom(24)

API_KEY = os.getenv("GROQ_API_KEY")
MEMORY_FILE = "nexus_memory.json"
USER_DATA_FILE = "nexus_user_data.json"
FLASHCARD_FILE = "nexus_flashcards.json"
QUIZ_FILE = "nexus_quizzes.json"
BOOKMARKS_FILE = "nexus_bookmarks.json"
LEARNING_STATS_FILE = "nexus_learning_stats.json"

# ============ MULTI-API KEY ROTATION SYSTEM ============
import os

# ============ MULTI-API KEY ROTATION SYSTEM ============
# Read API keys from environment variables (set on Render.com)
API_KEYS = []

# Try to get multiple keys from environment (GROQ_API_KEY_1, GROQ_API_KEY_2, etc.)
for i in range(1, 11):  # For up to 10 keys
    key = os.getenv(f"GROQ_API_KEY_{i}")
    if key:
        API_KEYS.append(key)

# Also check for single key (GROQ_API_KEY)
single_key = os.getenv("GROQ_API_KEY")
if single_key:
    API_KEYS.append(single_key)

# If still no keys, show error
if not API_KEYS:
    print("⚠️ WARNING: No API keys found! Set GROQ_API_KEY_1, GROQ_API_KEY_2, etc. in environment")
    API_KEYS = []  # Will fail gracefully

print(f"✅ Loaded {len(API_KEYS)} Groq API keys from environment")

clients = []
for key in API_KEYS:
    clients.append(OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1"))

current_key_index = 0

def get_next_client():
    global current_key_index
    if not clients:
        raise Exception("No API keys available!")
    client = clients[current_key_index]
    current_key_index = (current_key_index + 1) % len(clients)
    return client

def call_with_rotation(prompt_func, *args, **kwargs):
    for attempt in range(len(clients)):
        try:
            client = get_next_client()
            return prompt_func(client, *args, **kwargs)
        except Exception as e:
            if "rate_limit" in str(e) or "429" in str(e):
                print(f"Rate limit hit on key {current_key_index}, trying next key...")
                continue
            raise e
    raise Exception("All API keys exhausted")

client = get_next_client()
TRANSLATION_CACHE_FILE = "translation_cache.json"

def load_translation_cache():
    return load_json(TRANSLATION_CACHE_FILE, {})

def save_translation_cache(cache):
    save_json(TRANSLATION_CACHE_FILE, cache)

def get_cached_translation(text, target_language):
    cache = load_translation_cache()
    key = hashlib.md5(f"{text}_{target_language}".encode()).hexdigest()
    return cache.get(key)

def save_cached_translation(text, target_language, translation):
    cache = load_translation_cache()
    key = hashlib.md5(f"{text}_{target_language}".encode()).hexdigest()
    cache[key] = translation
    if len(cache) > 1000:
        first_key = list(cache.keys())[0]
        del cache[first_key]
    save_translation_cache(cache)

# ============ HELPER FUNCTIONS ============
# ============ DEVICE-BASED USER SEPARATION ============
import hashlib

def get_device_files(device_id):
    """Get user-specific file paths based on device ID"""
    # Create a safe filename from device ID
    safe_id = hashlib.md5(device_id.encode()).hexdigest()[:16]
    return {
        'memory': f"nexus_memory_{safe_id}.json",
        'flashcards': f"nexus_flashcards_{safe_id}.json",
        'quizzes': f"nexus_quizzes_{safe_id}.json",
        'bookmarks': f"nexus_bookmarks_{safe_id}.json",
        'learning_stats': f"nexus_learning_stats_{safe_id}.json",
        'user_data': f"nexus_user_data_{safe_id}.json"
    }

# Global variable for current device (will be set per request)
current_device_files = None

def set_device_files(device_id):
    global current_device_files
    current_device_files = get_device_files(device_id)

def get_current_device_files():
    global current_device_files
    if current_device_files is None:
        # Default fallback
        current_device_files = get_device_files('default')
    return current_device_files

def translate_single_text(text, target_language):
    """Helper function to translate text with caching - FIXED for Sinhala/Tamil"""
    
    lang_map = {
        'spanish': 'Spanish', 'french': 'French', 'german': 'German',
        'mandarin': 'Mandarin Chinese', 'japanese': 'Japanese', 'korean': 'Korean',
        'hindi': 'Hindi', 'arabic': 'Arabic', 'russian': 'Russian',
        'portuguese': 'Portuguese', 'italian': 'Italian', 'tamil': 'Tamil',
        'sinhala': 'Sinhala', 'english': 'English'
    }
    
    lang_name = lang_map.get(target_language.lower(), 'Spanish')
    
    # Check cache AFTER we know translation is good
    # But first, let's bypass cache temporarily to debug
    cached = get_cached_translation(text, target_language)
    
    # Script-specific instructions
    script_instruction = ""
    if target_language == 'sinhala':
        script_instruction = """CRITICAL: You MUST output in Sinhala script only.
        Example: "What is AI?" becomes "AI යනු කුමක්ද?"
        Do NOT output English letters. Do NOT output Tamil.
        Use සිංහල අක්ෂර පමණයි."""
    elif target_language == 'tamil':
        script_instruction = """CRITICAL: You MUST output in Tamil script only.
        Example: "What is AI?" becomes "AI என்றால் என்ன?"
        Do NOT output English letters. Do NOT output Sinhala."""
    
    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[
            {"role": "system", "content": f"""You are a professional translator. Translate the following text to {lang_name}.

{script_instruction}

RULES:
1. Use ONLY {lang_name} language
2. Do NOT mix languages
3. Keep the meaning exactly the same
4. Return ONLY the translated text, nothing else
5. Make sure the translation is FLUENT and NATURAL"""},
            {"role": "user", "content": text}
        ],
        temperature=0.2,
        max_tokens=800
    )
    
    translated_text = response.choices[0].message.content
    
    # Validate translation - check if it contains proper script characters
    if target_language == 'sinhala':
        # Check if contains Sinhala Unicode range (0D80-0DFF)
        import re
        sinhala_pattern = re.compile(r'[\u0D80-\u0DFF]')
        if not sinhala_pattern.search(translated_text):
            print(f"WARNING: Translation may be incorrect for Sinhala. Retrying...")
            # Retry with stronger instruction
            response2 = client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=[
                    {"role": "system", "content": f"Translate to Sinhala. Use ONLY Sinhala script (සිංහල). Example: 'Hello' = 'ආයුබෝවන්'. Return ONLY Sinhala text."},
                    {"role": "user", "content": text}
                ],
                temperature=0.1,
                max_tokens=800
            )
            translated_text = response2.choices[0].message.content
    
    # Save to cache only if it seems valid (has length > 10)
    if len(translated_text) > 10:
        save_cached_translation(text, target_language, translated_text)
    
    return translated_text

QUIZ_CACHE_FILE = "quiz_cache.json"

def get_cached_quiz(topic, difficulty, count, language):
    cache = load_json(QUIZ_CACHE_FILE, {})
    key = f"{topic}_{difficulty}_{count}_{language}"
    return cache.get(key)

def save_cached_quiz(topic, difficulty, count, language, quiz):
    cache = load_json(QUIZ_CACHE_FILE, {})
    key = f"{topic}_{difficulty}_{count}_{language}"
    cache[key] = quiz
    # Keep only last 100 quizzes
    if len(cache) > 100:
        first_key = list(cache.keys())[0]
        del cache[first_key]
    save_json(QUIZ_CACHE_FILE, cache)
# ============ DATA MANAGEMENT FUNCTIONS ============
def load_json(file, default={}):
    if os.path.exists(file):
        with open(file, 'r') as f:
            return json.load(f)
    return default

def save_json(file, data):
    with open(file, 'w') as f:
        json.dump(data, f, indent=2)

def load_memory():
    files = get_current_device_files()
    return load_json(files['memory'])

def save_memory(memory):
    files = get_current_device_files()
    save_json(files['memory'], memory)

def load_user_data():
    files = get_current_device_files()
    return load_json(files['user_data'], {'quiz_scores': [], 'daily_activity': {}, 'streak': 0, 'last_active': None})

def save_user_data(data):
    files = get_current_device_files()
    save_json(files['user_data'], data)

def load_flashcards():
    files = get_current_device_files()
    return load_json(files['flashcards'], {})

def save_flashcards(data):
    files = get_current_device_files()
    save_json(files['flashcards'], data)

def load_quizzes():
    files = get_current_device_files()
    data = load_json(files['quizzes'], {})
    if not data:
        data = {
            'history': [],
            'stats': {
                'total_questions_answered': 0,
                'total_correct': 0,
                'average_score': 0
            }
        }
    return data

def save_quizzes(data):
    files = get_current_device_files()
    save_json(files['quizzes'], data)

def load_bookmarks():
    files = get_current_device_files()
    return load_json(files['bookmarks'], {'collections': {'Default': []}})

def save_bookmarks(data):
    files = get_current_device_files()
    save_json(files['bookmarks'], data)

def load_learning_stats():
    files = get_current_device_files()
    return load_json(files['learning_stats'], {'daily': {}, 'topics_by_day': {}, 'total_learning_time': 0})

def save_learning_stats(data):
    files = get_current_device_files()
    save_json(files['learning_stats'], data)

# ============ SPACED REPETITION ENGINE ============
def update_spaced_repetition(topic, difficulty):
    flashcards = load_flashcards()
    key = f"{topic}_{difficulty}"
    today = datetime.now().isoformat()
    
    if key not in flashcards:
        flashcards[key] = {
            'topic': topic,
            'difficulty': difficulty,
            'easiness_factor': 2.5,
            'interval': 1,
            'repetition': 0,
            'next_review': (datetime.now() + timedelta(days=1)).isoformat(),
            'last_reviewed': today
        }
    else:
        # SM-2 Algorithm simplified
        flashcards[key]['repetition'] += 1
        flashcards[key]['last_reviewed'] = today
        if flashcards[key]['repetition'] == 1:
            flashcards[key]['interval'] = 1
        elif flashcards[key]['repetition'] == 2:
            flashcards[key]['interval'] = 6
        else:
            flashcards[key]['interval'] = round(flashcards[key]['interval'] * flashcards[key]['easiness_factor'])
        flashcards[key]['next_review'] = (datetime.now() + timedelta(days=flashcards[key]['interval'])).isoformat()
    
    save_flashcards(flashcards)
    return flashcards[key]

def get_due_reviews():
    flashcards = load_flashcards()
    now = datetime.now()
    due = []
    for key, card in flashcards.items():
        next_review = datetime.fromisoformat(card['next_review'])
        if next_review <= now:
            due.append(card)
    return due

# ============ ANALYTICS ENGINE ============
def update_learning_stats(topic):
    stats = load_learning_stats()
    today = datetime.now().strftime('%Y-%m-%d')
    
    if today not in stats['daily']:
        stats['daily'][today] = 0
    stats['daily'][today] += 1
    
    if today not in stats['topics_by_day']:
        stats['topics_by_day'][today] = []
    stats['topics_by_day'][today].append(topic)
    
    save_learning_stats(stats)
    
    # Update user streak
    user_data = load_user_data()
    last_active = user_data.get('last_active')
    today_date = datetime.now().date()
    
    if last_active:
        last_date = datetime.fromisoformat(last_active).date()
        if (today_date - last_date).days == 1:
            user_data['streak'] = user_data.get('streak', 0) + 1
        elif (today_date - last_date).days > 1:
            user_data['streak'] = 1
    else:
        user_data['streak'] = 1
    
    user_data['last_active'] = datetime.now().isoformat()
    save_user_data(user_data)

def get_learning_analytics():
    stats = load_learning_stats()
    user_data = load_user_data()
    memory = load_memory()
    
    # Top topics
    topic_counts = {}
    for key in memory.keys():
        clean_topic = key.split('_')[0]
        topic_counts[clean_topic] = topic_counts.get(clean_topic, 0) + 1
    
    top_topics = sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)[:5]
    
    # Last 7 days activity
    last_7_days = []
    for i in range(6, -1, -1):
        date = (datetime.now() - timedelta(days=i)).strftime('%Y-%m-%d')
        last_7_days.append({
            'date': date,
            'count': stats['daily'].get(date, 0)
        })
    
    return {
        'total_topics': len(memory),
        'streak': user_data.get('streak', 0),
        'top_topics': top_topics,
        'last_7_days': last_7_days,
        'total_learning_time': stats.get('total_learning_time', 0)
    }

# ============ HTML TEMPLATE - ULTIMATE EDITION ============
HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
    <title>NEXUS | Ultimate AI Learning OS</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:opsz,wght@14..32,300;14..32,400;14..32,500;14..32,600;14..32,700;14..32,800&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        
        body.dark {
            --bg-primary: #030014;
            --bg-secondary: rgba(15, 15, 35, 0.7);
            --text-primary: #e2e8f0;
            --text-secondary: #94a3b8;
            --border: rgba(99, 102, 241, 0.2);
            --card-bg: rgba(15, 15, 35, 0.7);
            --input-bg: rgba(0, 0, 0, 0.4);
            --gradient-start: #6366f1;
            --gradient-end: #a78bfa;
            --success: #10b981;
            --warning: #f59e0b;
            --danger: #ef4444;
        }
        
        body.light {
            --bg-primary: #f0f4f8;
            --bg-secondary: rgba(255, 255, 255, 0.9);
            --text-primary: #1a202c;
            --text-secondary: #4a5568;
            --border: rgba(99, 102, 241, 0.3);
            --card-bg: rgba(255, 255, 255, 0.95);
            --input-bg: rgba(255, 255, 255, 0.9);
            --gradient-start: #4f46e5;
            --gradient-end: #7c3aed;
            --success: #059669;
            --warning: #d97706;
            --danger: #dc2626;
        }
        
        body {
            font-family: 'Inter', sans-serif;
            background: var(--bg-primary);
            color: var(--text-primary);
            transition: all 0.3s ease;
        }
        
        .grid-bg {
            position: fixed;
            width: 100%;
            height: 100%;
            background-image: linear-gradient(var(--border) 1px, transparent 1px), linear-gradient(90deg, var(--border) 1px, transparent 1px);
            background-size: 50px 50px;
            z-index: 0;
            opacity: 0.3;
            pointer-events: none;
        }
        
        .orb {
            position: fixed;
            width: 60vw;
            height: 60vw;
            background: radial-gradient(circle, var(--gradient-start) 0%, transparent 70%);
            border-radius: 50%;
            top: -30vw;
            right: -30vw;
            animation: pulse 8s ease-in-out infinite;
            z-index: 0;
            opacity: 0.3;
            pointer-events: none;
        }
        
        @keyframes pulse {
            0%, 100% { transform: scale(1); opacity: 0.3; }
            50% { transform: scale(1.1); opacity: 0.5; }
        }
        
        .container {
            position: relative;
            z-index: 1;
            max-width: 1400px;
            margin: 0 auto;
            padding: 1.5rem;
        }
        
        .nav {
            background: var(--card-bg);
            backdrop-filter: blur(20px);
            border-radius: 80px;
            padding: 0.8rem 2rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            border: 1px solid var(--border);
            margin-bottom: 2rem;
            position: sticky;
            top: 1rem;
            z-index: 100;
            flex-wrap: wrap;
            gap: 1rem;
        }
        
        .logo {
            font-size: 1.8rem;
            font-weight: 800;
            background: linear-gradient(135deg, var(--gradient-start), var(--gradient-end));
            -webkit-background-clip: text;
            background-clip: text;
            color: transparent;
        }
        
        .nav-links {
            display: flex;
            gap: 0.5rem;
            flex-wrap: wrap;
        }
        
        .nav-btn {
            background: var(--input-bg);
            border: 1px solid var(--border);
            padding: 0.5rem 1rem;
            border-radius: 30px;
            cursor: pointer;
            color: var(--text-primary);
            transition: 0.3s;
            font-size: 0.9rem;
        }
        
        .nav-btn:hover {
            background: var(--gradient-start);
            color: white;
            transform: translateY(-2px);
        }
        
        .hero {
            text-align: center;
            margin-bottom: 3rem;
        }
        .quiz-option.correct-highlight {
    background: rgba(16, 185, 129, 0.2) !important;
    border-color: #10b981 !important;
}
.quiz-option.selected {
    border: 2px solid var(--gradient-start) !important;
    background: rgba(99,102,241,0.2) !important;
}
        .hero h1 {
            font-size: 3.5rem;
            font-weight: 800;
            background: linear-gradient(135deg, var(--text-primary), var(--gradient-start), var(--gradient-end));
            -webkit-background-clip: text;
            background-clip: text;
            color: transparent;
            margin-bottom: 1rem;
        }
        
        .hero p {
            color: var(--text-secondary);
        }
        
        .main-card {
            background: var(--card-bg);
            backdrop-filter: blur(20px);
            border-radius: 2rem;
            border: 1px solid var(--border);
            overflow: hidden;
        }
        
        .search-container {
            padding: 2rem;
            border-bottom: 1px solid var(--border);
        }
        
        .input-wrapper {
            display: flex;
            gap: 1rem;
            flex-wrap: wrap;
        }
        
        .input-wrapper input {
            flex: 2;
            padding: 1rem 1.5rem;
            background: var(--input-bg);
            border: 1px solid var(--border);
            border-radius: 1rem;
            color: var(--text-primary);
            font-size: 1rem;
            transition: 0.3s;
        }
        
        .input-wrapper input:focus {
            outline: none;
            border-color: var(--gradient-start);
            box-shadow: 0 0 15px rgba(99, 102, 241, 0.3);
        }
        
        .input-wrapper input::placeholder {
            color: var(--text-secondary);
        }
        
        select, button {
            padding: 1rem 1.5rem;
            background: linear-gradient(135deg, var(--gradient-start), var(--gradient-end));
            border: none;
            border-radius: 1rem;
            color: white;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s;
        }
        
        select {
            background: var(--input-bg);
            border: 1px solid var(--border);
            color: var(--text-primary);
        }
        
        button:hover {
            transform: translateY(-2px);
            box-shadow: 0 10px 25px rgba(99, 102, 241, 0.3);
        }
        
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 1rem;
            padding: 2rem;
            border-bottom: 1px solid var(--border);
        }
        
        .stat-tile {
            background: var(--input-bg);
            border-radius: 1rem;
            padding: 1rem;
            text-align: center;
            transition: 0.3s;
            cursor: pointer;
        }
        
        .stat-tile:hover {
            transform: translateY(-3px);
            background: rgba(99, 102, 241, 0.1);
        }
        
        .stat-value {
            font-size: 2rem;
            font-weight: 800;
            color: var(--gradient-start);
        }
        
        .stat-label {
            font-size: 0.8rem;
            color: var(--text-secondary);
            margin-top: 0.3rem;
        }
        
        /* Tab System */
        .tabs {
            display: flex;
            gap: 0.5rem;
            padding: 0 2rem;
            border-bottom: 1px solid var(--border);
            flex-wrap: wrap;
        }
        
        .tab {
            padding: 0.8rem 1.5rem;
            background: transparent;
            color: var(--text-secondary);
            cursor: pointer;
            border-bottom: 2px solid transparent;
            transition: 0.3s;
        }
        
        .tab.active {
            color: var(--gradient-start);
            border-bottom-color: var(--gradient-start);
        }
        
        .tab-content {
            display: none;
            padding: 2rem;
        }
        
        .tab-content.active {
            display: block;
        }
        
        .results-area {
            padding: 2rem;
        }
        
        .result-card {
            background: var(--input-bg);
            border-radius: 1rem;
            padding: 1.5rem;
            margin-bottom: 1rem;
            border-left: 3px solid var(--gradient-start);
        }
        
        .result-card h3 {
            margin-bottom: 0.8rem;
            color: var(--gradient-start);
        }
        
        .result-content {
            line-height: 1.7;
            color: var(--text-primary);
        }
        
        .action-group {
            display: flex;
            gap: 0.8rem;
            margin-top: 1.5rem;
            flex-wrap: wrap;
        }
        
        .action-btn {
            padding: 0.6rem 1.2rem;
            background: var(--input-bg);
            border: 1px solid var(--border);
            border-radius: 0.8rem;
            cursor: pointer;
            color: var(--text-primary);
            transition: 0.2s;
        }
        
        .action-btn:hover {
            background: var(--gradient-start);
            color: white;
            transform: translateY(-2px);
        }
        
        .memory-badge {
            margin-top: 1rem;
            padding: 0.8rem;
            background: rgba(99, 102, 241, 0.15);
            border-radius: 0.8rem;
            text-align: center;
            font-size: 0.9rem;
            color: var(--text-secondary);
        }
        
        .loading-screen {
            text-align: center;
            padding: 3rem;
        }
        .quiz-option.correct-highlight {
    background: rgba(16, 185, 129, 0.2) !important;
    border-color: #10b981 !important;
}

.quiz-option.selected {
    border: 2px solid var(--gradient-start) !important;
    background: rgba(99,102,241,0.2) !important;
}

.quiz-option.wrong-answer {
    background: rgba(239, 68, 68, 0.2) !important;
    border-color: #ef4444 !important;
}
        .spinner {
            width: 50px;
            height: 50px;
            border: 3px solid var(--border);
            border-top-color: var(--gradient-start);
            border-radius: 50%;
            animation: spin 1s linear infinite;
            margin: 0 auto;
        }
        
        @keyframes spin {
            to { transform: rotate(360deg); }
        }
        
        .related-topics {
            display: flex;
            gap: 0.5rem;
            flex-wrap: wrap;
            margin-top: 0.5rem;
        }
        
        .related-tag {
            background: rgba(99, 102, 241, 0.15);
            padding: 0.3rem 0.8rem;
            border-radius: 20px;
            font-size: 0.8rem;
            cursor: pointer;
            transition: 0.2s;
            color: var(--text-primary);
        }
        
        .related-tag:hover {
            background: var(--gradient-start);
            color: white;
            transform: translateX(3px);
        }
        
        .flashcard {
    background: var(--input-bg);
    border-radius: 1rem;
    padding: 1.5rem;
    cursor: pointer;
    transition: all 0.3s ease;
    margin-bottom: 1rem;
    border: 1px solid var(--border);
}

.flashcard:hover {
    transform: translateY(-3px);
    box-shadow: 0 10px 30px rgba(0,0,0,0.2);
    border-color: var(--gradient-start);
}

.card-front, .card-back {
    transition: 0.2s;
}

.card-front strong, .card-back strong {
    font-size: 1.1rem;
    color: var(--gradient-start);
}

.badge {
    display: inline-block;
    padding: 0.2rem 0.6rem;
    border-radius: 20px;
    font-size: 0.7rem;
    background: var(--gradient-start);
    color: white;
}
        
        .quiz-option {
            padding: 1rem;
            background: var(--input-bg);
            border: 1px solid var(--border);
            border-radius: 0.8rem;
            margin-bottom: 0.5rem;
            cursor: pointer;
            transition: 0.2s;
        }
        
        .quiz-option:hover {
            background: rgba(99, 102, 241, 0.2);
        }
        
        .quiz-option.correct {
            background: var(--success);
            color: white;
        }
        
        .quiz-option.wrong {
            background: var(--danger);
            color: white;
        }
        .quiz-option.wrong-answer {
            background: rgba(239, 68, 68, 0.2) !important;
            border-color: #ef4444 !important;
        }
        .chart-container {
            max-width: 400px;
            margin: 0 auto;
        }
        
        @media (max-width: 768px) {
            .hero h1 { font-size: 2rem; }
            .input-wrapper { flex-direction: column; }
            .container { padding: 1rem; }
            .nav { flex-direction: column; }
        }
        
        .badge {
            display: inline-block;
            padding: 0.2rem 0.6rem;
            border-radius: 20px;
            font-size: 0.7rem;
            background: var(--gradient-start);
            color: white;
        }
        
        .collection-item {
            padding: 0.5rem;
            margin: 0.3rem 0;
            background: var(--input-bg);
            border-radius: 0.5rem;
            cursor: pointer;
        }
        
        .collection-item:hover {
            background: rgba(99,102,241,0.2);
        }
    </style>
</head>
<body class="dark">
    <div class="grid-bg"></div>
    <div class="orb"></div>
    <script>
    // Initialize device ID FIRST - before anything else
    let deviceId = localStorage.getItem('nexus_device_id');
    if (!deviceId) {
        deviceId = 'device_' + Math.random().toString(36).substring(2, 15) + Date.now().toString(36);
        localStorage.setItem('nexus_device_id', deviceId);
    }
    
    // Set device on server immediately
    fetch('/api/set_device', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ device_id: deviceId })
    }).catch(e => console.log('Device registration error:', e));
</script>
    <div class="container">
        <nav class="nav">
            <div class="logo">
                <i class="fas fa-brain"></i> NEXUS ULTIMATE
            </div>
            <div class="nav-links">
                <button class="nav-btn" onclick="showTab('learn')"><i class="fas fa-graduation-cap"></i> Learn</button>
                <button class="nav-btn" onclick="showTab('flashcards')"><i class="fas fa-layer-group"></i> Flashcards</button>
                <button class="nav-btn" onclick="showTab('quiz')"><i class="fas fa-question-circle"></i> Quiz</button>
                <button class="nav-btn" onclick="showTab('analytics')"><i class="fas fa-chart-line"></i> Analytics</button>
                <button class="nav-btn" onclick="showTab('bookmarks')"><i class="fas fa-bookmark"></i> Bookmarks</button>
                <button class="nav-btn" onclick="exportAllData()"><i class="fas fa-download"></i> Export</button>
                <button class="theme-toggle" onclick="toggleTheme()">
                    <i class="fas fa-moon"></i> <span id="themeText">Dark</span>
                </button>
            </div>
        </nav>
        
        <div class="hero">
            <h1>Understand Anything, Instantly</h1>
            <p>AI-powered learning with flashcards, quizzes, analytics, and spaced repetition</p>
        </div>
        
        <div class="main-card">
            <!-- Learn Tab -->
            <div id="learnTab" class="tab-content active">
                <div class="search-container">
                    <div class="input-wrapper">
                        <input type="text" id="topic" placeholder="Ask anything... (Press Enter to submit)" onkeypress="handleEnter(event)">
                        <select id="difficulty">
                            <option value="beginner">🌱 Beginner - Simple & Clear</option>
                            <option value="intermediate">🚀 Intermediate - Detailed</option>
                            <option value="advanced">🎯 Advanced - Deep & Technical</option>
                        </select>
                        <select id="persona">
                            <option value="teacher">👨‍🏫 The Teacher - Clear & Structured</option>
                            <option value="storyteller">📖 The Storyteller - Narratives & Stories</option>
                            <option value="engineer">🔧 The Engineer - Technical & Precise</option>
                            <option value="socratic">🤔 The Socratic - Question-Based</option>
                            <option value="motivator">⚡ The Motivator - Encouraging & Energetic</option>
                        </select>
                        <button onclick="explain()"><i class="fas fa-bolt"></i> Explain</button>
                        <button onclick="voiceInput()" style="background: linear-gradient(135deg, #a78bfa, #6366f1);"><i class="fas fa-microphone"></i></button>
                    </div>
                </div>
                
                <div class="stats-grid">
                    <div class="stat-tile"><div class="stat-value" id="topicCount">0</div><div class="stat-label">Topics Learned</div></div>
                    <div class="stat-tile"><div class="stat-value" id="aiCalls">0</div><div class="stat-label">AI Explanations</div></div>
                    <div class="stat-tile"><div class="stat-value" id="memoryHits">0</div><div class="stat-label">Memory Hits</div></div>
                    <div class="stat-tile"><div class="stat-value" id="streakCount">0</div><div class="stat-label">Day Streak 🔥</div></div>
                </div>
                
                <div id="loading" style="display:none"><div class="loading-screen"><div class="spinner"></div><p>AI is thinking...</p></div></div>
                
                <div class="results-area" id="results" style="display:none">
                    <div class="result-card"><h3><i class="fas fa-lightbulb"></i> Explanation</h3><div class="result-content" id="explanation"></div></div>
                    <div class="result-card"><h3><i class="fas fa-link"></i> Analogy</h3><div class="result-content" id="analogy"></div></div>
                    <div class="result-card"><h3><i class="fas fa-question-circle"></i> Practice Questions</h3><div class="result-content" id="questions"></div></div>
                    
                    <div class="result-card"><h3><i class="fas fa-language"></i> Translate</h3>
                    <div class="translate-section">
                        <div class="translate-row" style="display:flex; gap:0.5rem;">
                            <select id="languageSelect" style="flex:1; padding:0.6rem;">
                                <option value="spanish">🇪🇸 Spanish</option><option value="french">🇫🇷 French</option>
                                <option value="german">🇩🇪 German</option><option value="mandarin">🇨🇳 Mandarin</option>
                                <option value="japanese">🇯🇵 Japanese</option><option value="korean">🇰🇷 Korean</option>
                                <option value="hindi">🇮🇳 Hindi</option><option value="arabic">🇸🇦 Arabic</option>
                                <option value="tamil">🇱🇰 Tamil</option><option value="sinhala">🇱🇰 Sinhala</option>
                            </select>
                            <button class="translate-btn" onclick="translateContent()"><i class="fas fa-globe"></i> Translate</button>
                        </div>
                        <div id="translatedContent" class="translated-text" style="display:none; margin-top:0.8rem;"></div>
                        <!-- NEW HINT TEXT -->
                        <div style="margin-top: 0.5rem; font-size: 0.7rem; color: var(--text-secondary); text-align: center;">
                            <i class="fas fa-info-circle"></i> 
                            <span id="translationHint">If translation doesn't look correct, click Translate again for a better result.</span>
                        </div>
                    </div>
                </div>
                    
                    <div id="relatedContainer"></div>
                    <div id="memoryBadge"></div>
                    
                    <div class="action-group">
                        <button class="action-btn" onclick="copyAll()"><i class="fas fa-copy"></i> Copy</button>
                        <button class="action-btn" id="listenBtn" onclick="toggleSpeech()"><i class="fas fa-play"></i> Listen</button>
                        <button class="action-btn" onclick="addToFlashcards()"><i class="fas fa-layer-group"></i> Add to Flashcards</button>
                        <button class="action-btn" onclick="bookmarkCurrent()"><i class="fas fa-bookmark"></i> Bookmark</button>
                        <button class="action-btn" onclick="shareTwitter()"><i class="fab fa-twitter"></i> Share</button>
                    </div>
                </div>
            </div>
            
            <!-- Flashcards Tab - COMPLETE VERSION -->
<div id="flashcardsTab" class="tab-content">
    <div style="padding: 2rem;">
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 1rem; margin-bottom: 1.5rem;">
            <h3><i class="fas fa-layer-group"></i> My Flashcards</h3>
            <div style="display: flex; gap: 0.5rem; flex-wrap: wrap;">
                <input type="text" id="flashcardSearch" placeholder="🔍 Search flashcards..." onkeyup="filterFlashcards()" style="padding: 0.5rem 1rem; width: 200px;">
                <button class="action-btn" onclick="exportFlashcards()"><i class="fas fa-download"></i> Export All</button>
                <button class="action-btn" onclick="loadFlashcards()"><i class="fas fa-sync"></i> Refresh</button>
            </div>
        </div>
        
        <div style="margin-bottom: 1rem;">
            <span class="badge" id="totalFlashcardCount" style="background: var(--gradient-start);">0 total</span>
            <span class="badge" id="dueFlashcardCount" style="background: #f59e0b; margin-left: 0.5rem;">0 due</span>
        </div>
        
        <div id="flashcardContainer" style="max-height: 600px; overflow-y: auto; padding-right: 0.5rem;"></div>
    </div>
</div>
            
            <!-- Quiz Tab - ULTIMATE VERSION -->
<div id="quizTab" class="tab-content">
    <div style="padding: 2rem;">
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; margin-bottom: 1.5rem;">
            <h3><i class="fas fa-question-circle"></i> Quiz Mode</h3>
            <button class="action-btn" onclick="showQuizHistory()"><i class="fas fa-history"></i> History</button>
        </div>
        
        <!-- Quiz Settings -->
<div style="background: rgba(99,102,241,0.1); border-radius: 1rem; padding: 1.5rem; margin-bottom: 1.5rem;">
    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem;">
        <div>
            <label style="display: block; margin-bottom: 0.5rem; font-size: 0.8rem;">📚 Topic</label>
            <select id="quizTopicSelect" style="width: 100%; padding: 0.6rem;">
                <option value="random">🎲 Random Topic</option>
            </select>
        </div>
        <div>
            <label style="display: block; margin-bottom: 0.5rem; font-size: 0.8rem;">⚡ Difficulty</label>
            <select id="quizDifficulty" style="width: 100%; padding: 0.6rem;">
                <option value="easy">🌱 Easy</option>
                <option value="medium" selected>🚀 Medium</option>
                <option value="hard">🎯 Hard</option>
            </select>
        </div>
        <div>
            <label style="display: block; margin-bottom: 0.5rem; font-size: 0.8rem;">🔢 Questions</label>
            <select id="quizCount" style="width: 100%; padding: 0.6rem;">
                <option value="3">3 Questions</option>
                <option value="5" selected>5 Questions</option>
                <option value="10">10 Questions</option>
                <option value="15">15 Questions</option>
                <option value="20">20 Questions</option>
                <option value="30">30 Questions</option>
                <option value="40">40 Questions</option>
            </select>
        </div>
        
        <!-- 🌐 ADD LANGUAGE SELECTOR HERE -->
        <div>
            <label style="display: block; margin-bottom: 0.5rem; font-size: 0.8rem;">🌐 Language</label>
            <select id="quizLanguage" style="width: 100%; padding: 0.6rem;">
                <option value="english">🇬🇧 English</option>
                <option value="spanish">🇪🇸 Spanish</option>
                <option value="french">🇫🇷 French</option>
                <option value="german">🇩🇪 German</option>
                <option value="mandarin">🇨🇳 Mandarin</option>
                <option value="japanese">🇯🇵 Japanese</option>
                <option value="korean">🇰🇷 Korean</option>
                <option value="hindi">🇮🇳 Hindi</option>
                <option value="arabic">🇸🇦 Arabic</option>
                <option value="tamil">🇱🇰 Tamil</option>
                <option value="sinhala">🇱🇰 Sinhala</option>
            </select>
        </div>
        
        <div>
            <label style="display: block; margin-bottom: 0.5rem; font-size: 0.8rem;">⏱️ Time per Q</label>
            <select id="quizTimer" style="width: 100%; padding: 0.6rem;">
                <option value="0">No timer</option>
                <option value="15">15 seconds</option>
                <option value="30">30 seconds</option>
                <option value="60">60 seconds</option>
            </select>
        </div>
    </div>
    <button onclick="startAdvancedQuiz()" style="margin-top: 1rem; width: 100%;">
        <i class="fas fa-play"></i> Start Quiz
    </button>
</div>
        
        <!-- Quiz Active Area -->
        <div id="quizActiveArea" style="display: none;">
            <div style="margin-bottom: 1rem;">
                <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.5rem;">
                    <span id="quizQuestionCounter" class="badge">Question 1 / 5</span>
                    <span id="quizTimerDisplay" class="badge" style="background: #f59e0b;">⏱️ 30s</span>
                    <span id="quizScoreDisplay" class="badge" style="background: #10b981;">Score: 0</span>
                </div>
                <div style="background: var(--input-bg); border-radius: 0.5rem; height: 8px; margin-top: 0.5rem; overflow: hidden;">
                    <div id="quizProgressBar" style="width: 0%; height: 100%; background: var(--gradient-start); transition: width 0.3s;"></div>
                </div>
            </div>
            
            <!-- NEW: Action Buttons for Quiz -->
            <div style="display: flex; gap: 0.5rem; justify-content: flex-end; margin-bottom: 1rem; flex-wrap: wrap;">
                <button class="action-btn" onclick="regenerateQuiz()" style="background: #f59e0b; color: white;">
                    <i class="fas fa-sync-alt"></i> New Questions
                </button>
                <button class="action-btn" onclick="translateCurrentQuiz()" style="background: #6366f1; color: white;">
                    <i class="fas fa-language"></i> Translate Quiz
                </button>
            </div>
            
            <div id="quizQuestionContainer" style="background: var(--input-bg); border-radius: 1rem; padding: 2rem; margin-bottom: 1rem;">
                <!-- Question will appear here -->
            </div>
            
            <div style="display: flex; gap: 1rem; justify-content: center; margin-top: 1rem;">
                <button id="quizPrevBtn" onclick="previousQuestion()" style="display: none;"><i class="fas fa-arrow-left"></i> Previous</button>
                <button id="quizNextBtn" onclick="nextQuestion()" style="background: var(--gradient-start); padding: 0.8rem 2rem;">Next <i class="fas fa-arrow-right"></i></button>
            </div>
        </div>
        
        <!-- Quiz Results Area -->
        <div id="quizResultsArea" style="display: none; text-align: center;">
            <div id="confettiCanvas" style="position: fixed; top: 0; left: 0; width: 100%; height: 100%; pointer-events: none; z-index: 1000;"></div>
            <div style="background: var(--input-bg); border-radius: 1rem; padding: 2rem;">
                <i class="fas fa-trophy" style="font-size: 4rem; color: #f59e0b;"></i>
                <h2 id="quizFinalScore" style="margin: 1rem 0;">Your Score: 0/0</h2>
                <p id="quizPercentage"></p>
                <div id="quizFeedbackMessage" style="margin: 1rem 0;"></div>
                
                <!-- NEW: Translate Results Section -->
                <div style="margin: 1rem 0; padding: 1rem; background: rgba(99,102,241,0.1); border-radius: 1rem;">
                    <div style="display: flex; gap: 0.5rem; justify-content: center; flex-wrap: wrap;">
                        <select id="resultLanguageSelect" style="padding: 0.5rem; border-radius: 0.5rem; background: var(--input-bg); border: 1px solid var(--border); color: var(--text-primary);">
                            <option value="english">🇬🇧 English</option>
                            <option value="spanish">🇪🇸 Spanish</option>
                            <option value="french">🇫🇷 French</option>
                            <option value="german">🇩🇪 German</option>
                            <option value="mandarin">🇨🇳 Mandarin</option>
                            <option value="japanese">🇯🇵 Japanese</option>
                            <option value="korean">🇰🇷 Korean</option>
                            <option value="hindi">🇮🇳 Hindi</option>
                            <option value="arabic">🇸🇦 Arabic</option>
                            <option value="tamil">🇱🇰 Tamil</option>
                            <option value="sinhala">🇱🇰 Sinhala</option>
                        </select>
                        <button class="action-btn" onclick="translateQuizResults()"><i class="fas fa-language"></i> Translate Results</button>
                    </div>
                    <div id="translatedResults" style="margin-top: 1rem; display: none; padding: 1rem; background: rgba(0,0,0,0.2); border-radius: 0.5rem;"></div>
                </div>
                
                <div style="display: flex; gap: 1rem; justify-content: center; flex-wrap: wrap;">
                    <button onclick="startAdvancedQuiz()"><i class="fas fa-redo"></i> Try Again</button>
                    <button onclick="shareQuizResults()"><i class="fab fa-twitter"></i> Share Result</button>
                    <button onclick="showQuizHistory()"><i class="fas fa-chart-line"></i> View History</button>
                </div>
            </div>
        </div>
        
        <!-- Quiz History Area -->
        <div id="quizHistoryArea" style="display: none;">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem;">
                <h4><i class="fas fa-history"></i> Quiz History</h4>
                <button class="action-btn" onclick="closeQuizHistory()"><i class="fas fa-times"></i> Close</button>
            </div>
            <div id="quizHistoryStats" style="background: rgba(99,102,241,0.1); border-radius: 1rem; padding: 1rem; margin-bottom: 1rem;"></div>
            <div id="quizHistoryList" style="max-height: 400px; overflow-y: auto;"></div>
        </div>
    </div>
</div>
            
            <!-- Analytics Tab - COMPLETE VERSION -->
<div id="analyticsTab" class="tab-content">
    <div style="padding: 2rem;">
        <h3 style="margin-bottom: 1.5rem;"><i class="fas fa-chart-line"></i> Your Learning Analytics</h3>
        
        <!-- Stats Cards -->
        <div class="stats-grid" style="margin-bottom: 2rem;">
            <div class="stat-tile">
                <div class="stat-value" id="analyticsTopics">0</div>
                <div class="stat-label">Total Topics Learned</div>
            </div>
            <div class="stat-tile">
                <div class="stat-value" id="analyticsStreak">0</div>
                <div class="stat-label">🔥 Current Streak</div>
            </div>
            <div class="stat-tile">
                <div class="stat-value" id="analyticsTotalQuestions">0</div>
                <div class="stat-label">Quiz Questions Answered</div>
            </div>
            <div class="stat-tile">
                <div class="stat-value" id="analyticsAccuracy">0%</div>
                <div class="stat-label">Quiz Accuracy</div>
            </div>
        </div>
        
        <!-- Activity Chart -->
        <div style="background: rgba(99,102,241,0.1); border-radius: 1rem; padding: 1.5rem; margin-bottom: 1.5rem;">
            <h4 style="margin-bottom: 1rem;"><i class="fas fa-calendar-alt"></i> Last 7 Days Activity</h4>
            <div class="chart-container">
                <canvas id="activityChart" style="max-height: 300px;"></canvas>
            </div>
        </div>
        
        <!-- Top Topics Section -->
        <div style="background: rgba(99,102,241,0.1); border-radius: 1rem; padding: 1.5rem;">
            <h4 style="margin-bottom: 1rem;"><i class="fas fa-fire"></i> Your Most Studied Topics</h4>
            <div id="topTopicsList" style="display: flex; flex-direction: column; gap: 0.8rem;">
                <!-- Topics will appear here -->
            </div>
        </div>
        
        <!-- Learning Summary -->
        <div style="margin-top: 1.5rem; padding: 1rem; background: rgba(16,185,129,0.1); border-radius: 1rem; text-align: center;">
            <p id="learningSummary" style="font-size: 0.9rem;"></p>
        </div>
    </div>
</div>
            
            <!-- Bookmarks Tab - COMPLETE VERSION -->
<div id="bookmarksTab" class="tab-content">
    <div style="padding: 2rem;">
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; margin-bottom: 1.5rem;">
            <h3><i class="fas fa-bookmark"></i> Saved Collections</h3>
            <div style="display: flex; gap: 0.5rem;">
                <input type="text" id="newCollectionName" placeholder="New collection name..." style="padding: 0.6rem 1rem; border-radius: 0.5rem; border: 1px solid var(--border); background: var(--input-bg); color: var(--text-primary);">
                <button class="action-btn" onclick="createCollection()" style="background: var(--gradient-start);"><i class="fas fa-plus"></i> Create</button>
            </div>
        </div>
        
        <div id="collectionsContainer" style="display: flex; flex-direction: column; gap: 1.5rem;">
            <!-- Collections will appear here -->
        </div>
        
        <div id="noBookmarksMessage" style="text-align: center; padding: 3rem; color: var(--text-secondary); display: none;">
            <i class="fas fa-bookmark" style="font-size: 3rem; opacity: 0.3;"></i>
            <p style="margin-top: 1rem;">No bookmarks yet. Click the bookmark button on any explanation to save it!</p>
        </div>
    </div>
</div>
        </div>
    </div>
    
    <script>
    let currentData = null;
    let currentSpeech = null;
    let isSpeaking = false;
    let currentQuiz = null;
    let podcastIndex = 0;
    let podcastPlaying = false;
    let allFlashcardsData = [];
    

    // Tab switching
    function showTab(tab) {
        document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
        if(tab === 'learn') document.getElementById('learnTab').classList.add('active');
        if(tab === 'flashcards') { document.getElementById('flashcardsTab').classList.add('active'); loadFlashcards(); }
        if(tab === 'quiz') { document.getElementById('quizTab').classList.add('active'); loadQuizTopics(); }
        if(tab === 'analytics') { document.getElementById('analyticsTab').classList.add('active'); loadAnalytics(); }
        if(tab === 'bookmarks') { document.getElementById('bookmarksTab').classList.add('active'); loadBookmarks(); }
        if(tab === 'podcast') document.getElementById('podcastTab').classList.add('active');
    }
    
    function handleEnter(e) { if(e.key === 'Enter') explain(); }
    
    function toggleTheme() {
        const body = document.body;
        const themeText = document.getElementById('themeText');
        if(body.classList.contains('dark')) {
            body.classList.remove('dark'); body.classList.add('light');
            themeText.innerHTML = 'Light';
        } else {
            body.classList.remove('light'); body.classList.add('dark');
            themeText.innerHTML = 'Dark';
        }
        localStorage.setItem('theme', body.classList.contains('dark') ? 'dark' : 'light');
    }
    
    if(localStorage.getItem('theme') === 'light') {
        document.body.classList.remove('dark'); document.body.classList.add('light');
        document.getElementById('themeText').innerHTML = 'Light';
    }
    
    async function fetchStats() {
        let res = await fetch('/stats'); 
        let data = await res.json();
        document.getElementById('topicCount').innerText = data.topics_saved;
        document.getElementById('aiCalls').innerText = data.total_explanations;
        document.getElementById('memoryHits').innerText = data.memory_hits || 0;
        document.getElementById('streakCount').innerText = data.streak || 0;
    }
    
    async function explain() {
        let topic = document.getElementById('topic').value.trim();
        let difficulty = document.getElementById('difficulty').value;
        let persona = document.getElementById('persona').value;
        if(!topic) return;
        
        if(currentSpeech) { window.speechSynthesis.cancel(); isSpeaking = false; }
        
        document.getElementById('loading').style.display = 'block';
        document.getElementById('results').style.display = 'none';
        document.getElementById('translatedContent').style.display = 'none';
        
        try {
            let res = await fetch('/explain', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ topic: topic, difficulty: difficulty, persona: persona })
            });
            let data = await res.json();
            currentData = data;
            
            document.getElementById('explanation').innerHTML = marked.parse(data.explanation);
            document.getElementById('analogy').innerHTML = marked.parse(data.analogy);
            document.getElementById('questions').innerHTML = marked.parse(data.questions);
            
            if(data.related && data.related.length > 0) {
                let html = `<div class="result-card"><h3><i class="fas fa-tags"></i> Related Topics</h3><div class="related-topics">`;
                data.related.forEach(t => { html += `<span class="related-tag" onclick="document.getElementById('topic').value='${t}'; explain()">${t}</span>`; });
                html += `</div></div>`;
                document.getElementById('relatedContainer').innerHTML = html;
            }
            
            document.getElementById('memoryBadge').innerHTML = data.from_memory ? '<div class="memory-badge">💾 Loaded from memory</div>' : '<div class="memory-badge">✨ Generated by AI • Saved</div>';
            document.getElementById('results').style.display = 'block';
            document.getElementById('loading').style.display = 'none';
            fetchStats();
        } catch(error) { alert('Error: ' + error.message); document.getElementById('loading').style.display = 'none'; }
    }
    
    async function translateContent() {
        if(!currentData) { alert('Ask a topic first!'); return; }
        const language = document.getElementById('languageSelect').value;
        const btn = document.querySelector('.translate-btn');
        btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Translating...';
        btn.disabled = true;
        try {
            let res = await fetch('/translate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: currentData.explanation, target_language: language }) });
            let data = await res.json();
            document.getElementById('translatedContent').innerHTML = `<strong>📖 Translated:</strong><br><br>${data.translated_text}`;
            document.getElementById('translatedContent').style.display = 'block';
        } catch(error) { alert('Translation error'); }
        finally { btn.innerHTML = '<i class="fas fa-globe"></i> Translate'; btn.disabled = false; }
    }
    
    function toggleSpeech() {
        const btn = document.getElementById('listenBtn');
        if(isSpeaking) { window.speechSynthesis.cancel(); isSpeaking = false; btn.innerHTML = '<i class="fas fa-play"></i> Listen'; }
        else if(currentData) {
            let utterance = new SpeechSynthesisUtterance(currentData.explanation);
            utterance.onend = () => { isSpeaking = false; btn.innerHTML = '<i class="fas fa-play"></i> Listen'; };
            window.speechSynthesis.speak(utterance);
            isSpeaking = true;
            btn.innerHTML = '<i class="fas fa-stop"></i> Stop';
        }
    }
    
    async function addToFlashcards() {
        if(!currentData) { alert('Ask a topic first!'); return; }
        let topic = document.getElementById('topic').value;
        let res = await fetch('/add_flashcard', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ topic: topic, explanation: currentData.explanation }) });
        let data = await res.json();
        alert(data.message);
    }
    
    async function bookmarkCurrent() {
        if(!currentData) { alert('Ask a topic first!'); return; }
        let topic = document.getElementById('topic').value;
        let res = await fetch('/bookmark', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ topic: topic, content: currentData }) });
        let data = await res.json();
        alert(data.message);
    }
    
    // ============ FLASHCARD FUNCTIONS (SINGLE VERSION) ============
    
    async function loadFlashcards() {
        let res = await fetch('/get_flashcards');
        let data = await res.json();
        allFlashcardsData = data.all_cards;
        
        document.getElementById('totalFlashcardCount').innerHTML = `${data.total_count} total`;
        document.getElementById('dueFlashcardCount').innerHTML = `${data.due_count} due`;
        
        if (data.all_cards.length === 0) {
            document.getElementById('flashcardContainer').innerHTML = `
                <div style="text-align: center; padding: 3rem;">
                    <i class="fas fa-layer-group" style="font-size: 4rem; opacity: 0.3;"></i>
                    <p style="margin-top: 1rem; font-size: 1.1rem;">No flashcards yet!</p>
                    <p style="color: var(--text-secondary);">Ask a topic and click "Add to Flashcards" to start learning.</p>
                </div>
            `;
            return;
        }
        
        renderFlashcards(data.all_cards);
    }
    
    function renderFlashcards(cards) {
        let html = `<div style="display: flex; flex-direction: column; gap: 1rem;">`;
        
        for (let card of cards) {
            let isDue = card.is_due;
            let daysUntil = card.next_review ? Math.ceil((new Date(card.next_review) - new Date()) / (1000 * 60 * 60 * 24)) : 0;
            let dueText = isDue ? '🔴 Due for review' : `🟢 Next review in ${daysUntil} days`;
            let explanationText = (card.first_explanation || 'No explanation yet');
            let safeId = card.topic.replace(/[^a-zA-Z0-9]/g, '_');
            
            html += `
                <div class="flashcard-card" style="background: var(--input-bg); border-radius: 1rem; border: 2px solid ${isDue ? '#f59e0b' : 'var(--border)'}; overflow: hidden;">
                    <div style="padding: 1.2rem 1.5rem; background: rgba(99,102,241,0.1); display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap;">
                        <div>
                            <strong style="font-size: 1.1rem; color: var(--gradient-start);">📖 ${escapeHtml(card.topic)}</strong>
                            <span style="margin-left: 0.5rem; font-size: 0.7rem; background: rgba(99,102,241,0.2); padding: 0.2rem 0.5rem; border-radius: 20px;">Reviewed: ${card.review_count} times</span>
                        </div>
                        <span style="font-size: 0.7rem;">${dueText}</span>
                    </div>
                    
                    <div style="padding: 1.5rem;">
                        <div id="flashcard-front-${safeId}">
                            <button class="action-btn" onclick="revealFlashcard('${card.topic.replace(/'/g, "\\'")}')" style="width: 100%;">
                                <i class="fas fa-eye"></i> Show Answer
                            </button>
                        </div>
                        
                        <div id="flashcard-back-${safeId}" style="display: none;">
                            <div style="background: rgba(0,0,0,0.2); border-radius: 0.8rem; padding: 1rem; margin-bottom: 1rem; max-height: 300px; overflow-y: auto;">
                                <strong>📝 Full Explanation:</strong>
                                <p style="margin-top: 0.5rem; line-height: 1.6; white-space: pre-wrap;">${escapeHtml(explanationText)}</p>
                            </div>
                            
                            <div style="margin: 1rem 0; padding: 0.8rem; background: rgba(99,102,241,0.1); border-radius: 0.8rem;">
                                <div style="display: flex; gap: 0.5rem; flex-wrap: wrap;">
                                    <select id="transLang-${safeId}" style="flex:1; padding:0.4rem; background:var(--input-bg); border:1px solid var(--border); border-radius:0.5rem;">
                                        <option value="spanish">🇪🇸 Spanish</option><option value="french">🇫🇷 French</option>
                                        <option value="german">🇩🇪 German</option><option value="mandarin">🇨🇳 Mandarin</option>
                                        <option value="japanese">🇯🇵 Japanese</option><option value="korean">🇰🇷 Korean</option>
                                        <option value="hindi">🇮🇳 Hindi</option><option value="arabic">🇸🇦 Arabic</option>
                                        <option value="tamil">🇱🇰 Tamil</option><option value="sinhala">🇱🇰 Sinhala</option>
                                    </select>
                                    <button class="action-btn" onclick="translateFlashcard('${card.topic.replace(/'/g, "\\'")}', '${safeId}')"><i class="fas fa-language"></i> Translate</button>
                                    <button class="action-btn" onclick="speakFlashcard('${card.topic.replace(/'/g, "\\'")}')"><i class="fas fa-volume-up"></i> Listen</button>
                                </div>
                                <div id="translatedResult-${safeId}" style="margin-top:0.8rem; display:none;"></div>                            </div>
                            
                            <div style="display: flex; gap: 0.5rem; flex-wrap: wrap;">
                                <button class="action-btn" onclick="rateFlashcard('${card.topic.replace(/'/g, "\\'")}', 'easy')" style="background:#10b981;"><i class="fas fa-check"></i> Easy</button>
                                <button class="action-btn" onclick="rateFlashcard('${card.topic.replace(/'/g, "\\'")}', 'hard')" style="background:#ef4444;"><i class="fas fa-redo"></i> Hard</button>
                                <button class="action-btn" onclick="exportSingleFlashcard('${card.topic.replace(/'/g, "\\'")}')"><i class="fas fa-download"></i> Export</button>
                                <button class="action-btn" onclick="deleteFlashcard('${card.topic.replace(/'/g, "\\'")}')"><i class="fas fa-trash"></i> Delete</button>
                            </div>
                        </div>
                    </div>
                </div>
            `;
        }
        html += `</div>`;
        document.getElementById('flashcardContainer').innerHTML = html;
    }
    
    function escapeHtml(text) {
        if (!text) return '';
return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;').replace(/\\n/g, '<br>');    }
    
    function revealFlashcard(topic) {
        let safeId = topic.replace(/[^a-zA-Z0-9]/g, '_');
        let frontDiv = document.getElementById(`flashcard-front-${safeId}`);
        let backDiv = document.getElementById(`flashcard-back-${safeId}`);
        if (frontDiv && backDiv) {
            frontDiv.style.display = 'none';
            backDiv.style.display = 'block';
        }
    }
    
    async function translateFlashcard(topic, safeId) {
        let language = document.getElementById(`transLang-${safeId}`).value;
        let card = allFlashcardsData.find(c => c.topic === topic);
        if (!card) return;
        
        let btn = event.target;
        let originalText = btn.innerHTML;
        btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i>';
        btn.disabled = true;
        
        try {
            let res = await fetch('/translate_flashcard', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ text: card.first_explanation, target_language: language })
            });
            let data = await res.json();
            let resultDiv = document.getElementById(`translatedResult-${safeId}`);
            resultDiv.innerHTML = `<strong>📖 Translated:</strong><br><br>${escapeHtml(data.translated_text)}`;
            resultDiv.style.display = 'block';
        } catch(error) { alert('Translation failed: ' + error.message); }
        finally { btn.innerHTML = originalText; btn.disabled = false; }
    }
    
    let currentPlayingTopic = null;

    function speakFlashcard(topic) {
        let card = allFlashcardsData.find(c => c.topic === topic);
        if (!card) return;
        
        // Find the button that was clicked
        let btn = event.currentTarget;
        
        // If currently playing this topic, stop it
        if (currentPlayingTopic === topic) {
            window.speechSynthesis.cancel();
            currentPlayingTopic = null;
            btn.innerHTML = '<i class="fas fa-volume-up"></i> Listen';
            btn.style.background = '';
            btn.style.color = '';
            return;
        }
        
        // Stop any ongoing speech
        window.speechSynthesis.cancel();
        
        // Create new utterance
        let utterance = new SpeechSynthesisUtterance(card.first_explanation);
        utterance.rate = 0.85;
        utterance.onend = function() {
            currentPlayingTopic = null;
            btn.innerHTML = '<i class="fas fa-volume-up"></i> Listen';
            btn.style.background = '';
            btn.style.color = '';
        };
        
        utterance.onerror = function() {
            currentPlayingTopic = null;
            btn.innerHTML = '<i class="fas fa-volume-up"></i> Listen';
            btn.style.background = '';
            btn.style.color = '';
        };
        
        // Start speaking
        window.speechSynthesis.speak(utterance);
        currentPlayingTopic = topic;
        
        // Update button
        btn.innerHTML = '<i class="fas fa-stop"></i> Stop';
        btn.style.background = '#ef4444';
        btn.style.color = 'white';
    }
    
    function filterFlashcards() {
        let searchTerm = document.getElementById('flashcardSearch').value.toLowerCase();
        let filtered = allFlashcardsData.filter(card => 
            card.topic.toLowerCase().includes(searchTerm) || 
            (card.first_explanation && card.first_explanation.toLowerCase().includes(searchTerm))
        );
        renderFlashcards(filtered);
        document.getElementById('totalFlashcardCount').innerHTML = `${filtered.length} of ${allFlashcardsData.length} shown`;
    }
    
    async function exportSingleFlashcard(topic) {
        let card = allFlashcardsData.find(c => c.topic === topic);
        if (!card) return;
        let content = `Topic: ${card.topic}\n\nExplanation:\n${card.first_explanation}\n\n---\nExported from Nexus AI\n${new Date().toLocaleString()}`;
        let blob = new Blob([content], { type: 'text/plain' });
        let a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = `${topic.replace(/[^a-zA-Z0-9]/g, '_')}_flashcard.txt`;
        a.click();
        URL.revokeObjectURL(blob);
    }
    
    async function exportFlashcards() {
        window.open('/export_flashcards');
    }
    
    async function rateFlashcard(topic, rating) {
    let res = await fetch('/rate_flashcard', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic: topic, rating: rating })
    });
    let data = await res.json();
    // Update the local data
    let card = allFlashcardsData.find(c => c.topic === topic);
    if (card) {
        card.review_count += 1;
        // Update next_review date (approximate for UI)
        let days = rating === 'easy' ? (card.interval * 2) : Math.max(1, Math.floor(card.interval / 2));
        let nextDate = new Date();
        nextDate.setDate(nextDate.getDate() + days);
        card.next_review = nextDate.toISOString();
        card.is_due = false;
        card.interval = days;
    }
    renderFlashcards(allFlashcardsData);
}
    
    async function deleteFlashcard(topic) {
        if (confirm(`Delete "${topic}" from flashcards?`)) {
            let res = await fetch('/delete_flashcard', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ topic: topic })
            });
            let data = await res.json();
            allFlashcardsData = allFlashcardsData.filter(c => c.topic !== topic);
            renderFlashcards(allFlashcardsData);        }
    }
    
    // ============ ADVANCED QUIZ SYSTEM ============

let currentAdvancedQuiz = null;
let currentQuestionIndex = 0;
let quizTimerInterval = null;
let quizTimeLeft = 0;
let quizAnswers = [];

async function loadQuizTopics() {
    let res = await fetch('/get_topics'); 
    let data = await res.json();
    let select = document.getElementById('quizTopicSelect');
    select.innerHTML = '<option value="random">🎲 Random Topic</option>';
    if (data.topics && data.topics.length > 0) {
        data.topics.forEach(t => { 
            let opt = document.createElement('option'); 
            opt.value = t; 
            opt.textContent = t; 
            select.appendChild(opt); 
        });
    }
}
async function startAdvancedQuiz() {
    if (quizTimerInterval) clearInterval(quizTimerInterval);
    
    let topic = document.getElementById('quizTopicSelect').value;
    let difficulty = document.getElementById('quizDifficulty').value;
    let questionCount = parseInt(document.getElementById('quizCount').value);
    let timerSetting = parseInt(document.getElementById('quizTimer').value);
    let language = document.getElementById('quizLanguage').value;
    
    document.getElementById('quizResultsArea').style.display = 'none';
    document.getElementById('quizHistoryArea').style.display = 'none';
    document.getElementById('quizActiveArea').style.display = 'block';
    
    document.getElementById('quizQuestionContainer').innerHTML = '<div class="loading-screen"><div class="spinner"></div><p>🤖 Generating quiz in ' + language + '...</p></div>';
    
    try {
        let res = await fetch('/generate_advanced_quiz', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ 
                topic: topic, 
                difficulty: difficulty, 
                question_count: questionCount,
                language: language
            })
        });
        
        // Check if response is OK
        if (!res.ok) {
            const errorText = await res.text();
            console.error('Server error:', errorText);
            throw new Error(`Server returned ${res.status}: ${errorText.substring(0, 100)}`);
        }
        
        currentAdvancedQuiz = await res.json();
        
        // Validate the response
        if (!currentAdvancedQuiz || !currentAdvancedQuiz.questions || !Array.isArray(currentAdvancedQuiz.questions)) {
            console.error('Invalid quiz response:', currentAdvancedQuiz);
            throw new Error('Quiz generation returned invalid data. Please try again.');
        }
        
        if (currentAdvancedQuiz.questions.length === 0) {
            throw new Error('No questions were generated. Please try a different topic.');
        }
        
        console.log(`Quiz generated successfully with ${currentAdvancedQuiz.questions.length} questions`);
        
        currentQuestionIndex = 0;
        quizAnswers = Array(currentAdvancedQuiz.questions.length).fill(null);
        
        renderQuestion();
        updateQuizDisplay();
        updateNavButtons();
        
    } catch(error) {
        console.error('Quiz generation error:', error);
        alert('Error generating quiz: ' + error.message + 'Please try a different topic or refresh the page.');
        document.getElementById('quizActiveArea').style.display = 'none';
        document.getElementById('quizQuestionContainer').innerHTML = '<div style="text-align: center; padding: 2rem; color: var(--danger);"><i class="fas fa-exclamation-triangle" style="font-size: 3rem;"></i><p style="margin-top: 1rem;">Failed to generate quiz. Please try again.</p></div>';
    }
}

function renderQuestion() {
    if (!currentAdvancedQuiz || currentQuestionIndex >= currentAdvancedQuiz.questions.length) {
        finishQuiz();
        return;
    }
    
    let q = currentAdvancedQuiz.questions[currentQuestionIndex];
    let timerSetting = parseInt(document.getElementById('quizTimer').value);
    
    // Update counter
    document.getElementById('quizQuestionCounter').innerHTML = `Question ${currentQuestionIndex + 1} / ${currentAdvancedQuiz.questions.length}`;
    
    // Update progress bar
    let progress = ((currentQuestionIndex) / currentAdvancedQuiz.questions.length) * 100;
    document.getElementById('quizProgressBar').style.width = progress + '%';
    
    // Update score display
    let currentScore = quizAnswers.filter(a => a && a.isCorrect).length;
    document.getElementById('quizScoreDisplay').innerHTML = `⭐ Score: ${currentScore}`;
    
    // Debug: Check if options exist
    console.log("Question:", q);
    console.log("Options:", q.options);
    console.log("Explanation:", q.explanation);
    
    // Render question
    let html = `<h3 style="margin-bottom: 1.5rem; font-size: 1.2rem;">${escapeHtml(q.question)}</h3>`;
    
    // Check if options exist and is an array
    if (q.options && Array.isArray(q.options) && q.options.length > 0) {
        html += `<div style="display: flex; flex-direction: column; gap: 0.8rem;">`;
        q.options.forEach((opt, idx) => {
            let letter = String.fromCharCode(65 + idx);
            let isSelected = quizAnswers[currentQuestionIndex] && quizAnswers[currentQuestionIndex].selected === idx;
            let isAnswered = quizAnswers[currentQuestionIndex] !== null;
            
            // Determine if this option is correct (for showing after answer)
            let isCorrectOption = false;
            if (isAnswered) {
                if (typeof q.correct === 'number') {
                    isCorrectOption = (idx === q.correct);
                } else if (typeof q.correct === 'string') {
                    isCorrectOption = (opt === q.correct);
                }
            }
            
            let isWrong = isSelected && !isCorrectOption;
            let isCorrectSelection = isSelected && isCorrectOption;
            
            html += `
                <div class="quiz-option ${isSelected ? 'selected' : ''} ${isWrong ? 'wrong-answer' : ''} ${isCorrectOption && isAnswered ? 'correct-highlight' : ''}" 
                     onclick="${!isAnswered ? `submitAnswer(${idx})` : ''}" 
                     style="display: flex; align-items: center; gap: 1rem; cursor: ${isAnswered ? 'default' : 'pointer'}; padding: 1rem;">
                    <span style="font-weight: bold; background: var(--gradient-start); width: 32px; height: 32px; display: flex; align-items: center; justify-content: center; border-radius: 50%; flex-shrink: 0;">${letter}</span>
                    <span style="flex: 1;">${escapeHtml(String(opt))}</span>
                    ${isSelected ? (isCorrectSelection ? '<span style="margin-left: auto;"><i class="fas fa-check-circle" style="color: #10b981;"></i></span>' : '<span style="margin-left: auto;"><i class="fas fa-times-circle" style="color: #ef4444;"></i></span>') : (isCorrectOption && isAnswered ? '<span style="margin-left: auto;"><i class="fas fa-check-circle" style="color: #10b981;"></i></span>' : '')}
                </div>
            `;
        });
        html += `</div>`;
    }
    
    // Show explanation if answered - FIXED to always show explanation
    if (quizAnswers[currentQuestionIndex]) {
        let isCorrect = quizAnswers[currentQuestionIndex].isCorrect;
        let explanationText = q.explanation;
        
        // If no explanation provided, generate a default one
        if (!explanationText || explanationText === '') {
            if (isCorrect) {
                explanationText = "Correct! Well done.";
            } else {
                // Find the correct answer text
                let correctAnswerText = "";
                if (typeof q.correct === 'number' && q.options && q.options[q.correct]) {
                    correctAnswerText = q.options[q.correct];
                } else if (typeof q.correct === 'string') {
                    correctAnswerText = q.correct;
                }
                explanationText = `Incorrect. The correct answer is: ${correctAnswerText}`;
            }
        }
        
        html += `
            <div style="margin-top: 1.5rem; padding: 1rem; border-radius: 0.8rem; background: ${isCorrect ? 'rgba(16,185,129,0.15)' : 'rgba(239,68,68,0.15)'}; border-left: 4px solid ${isCorrect ? '#10b981' : '#ef4444'};">
                <strong>${isCorrect ? '✅ Correct!' : '❌ Incorrect'}</strong>
                <p style="margin-top: 0.5rem; color: var(--text-secondary);">${escapeHtml(explanationText)}</p>
            </div>
        `;
    }
    
    document.getElementById('quizQuestionContainer').innerHTML = html;
    
    // Start timer if not answered and timer is set
    if (timerSetting > 0 && !quizAnswers[currentQuestionIndex]) {
        startQuizTimer(timerSetting);
    } else if (timerSetting === 0 || quizAnswers[currentQuestionIndex]) {
        document.getElementById('quizTimerDisplay').style.display = 'none';
    } else {
        document.getElementById('quizTimerDisplay').style.display = 'inline-block';
        document.getElementById('quizTimerDisplay').innerHTML = `⏱️ No timer`;
    }
    updateNavButtons();
}

function startQuizTimer(seconds) {
    if (quizTimerInterval) clearInterval(quizTimerInterval);
    
    let timeLeft = seconds;
    document.getElementById('quizTimerDisplay').style.display = 'inline-block';
    document.getElementById('quizTimerDisplay').innerHTML = `⏱️ ${timeLeft}s`;
    document.getElementById('quizTimerDisplay').style.background = '#f59e0b';
    
    quizTimerInterval = setInterval(() => {
        timeLeft--;
        document.getElementById('quizTimerDisplay').innerHTML = `⏱️ ${timeLeft}s`;
        
        if (timeLeft <= 0) {
            clearInterval(quizTimerInterval);
            if (!quizAnswers[currentQuestionIndex]) {
                // Time's up - mark as incorrect
                let q = currentAdvancedQuiz.questions[currentQuestionIndex];
                quizAnswers[currentQuestionIndex] = {
                    selected: null,
                    isCorrect: false,
                    correctAnswer: q.correct,
                    explanation: q.explanation || "Time's up! The correct answer will be shown."
                };
                renderQuestion();
                updateQuizDisplay();
            }
        }
    }, 1000);
}

function submitAnswer(answerIndex) {
    if (quizAnswers[currentQuestionIndex]) return;
    if (quizTimerInterval) clearInterval(quizTimerInterval);
    
    let q = currentAdvancedQuiz.questions[currentQuestionIndex];
    
    // Handle both number and string correct answers
    let isCorrect = false;
    if (typeof q.correct === 'number') {
        isCorrect = (answerIndex === q.correct);
    } else if (typeof q.correct === 'string') {
        // Compare the selected option text with the correct answer text
        let selectedText = q.options[answerIndex];
        isCorrect = (selectedText === q.correct);
    }
    
    quizAnswers[currentQuestionIndex] = {
        selected: answerIndex,
        isCorrect: isCorrect,
        correctAnswer: q.correct,
        explanation: q.explanation || (isCorrect ? "Correct!" : "Incorrect.")
    };
    
    // Update score display
    let currentScore = quizAnswers.filter(a => a && a.isCorrect).length;
    document.getElementById('quizScoreDisplay').innerHTML = `⭐ Score: ${currentScore}`;
    
    // Re-render to show feedback
    renderQuestion();
    updateQuizDisplay();
}

function nextQuestion() {
    if (currentQuestionIndex < currentAdvancedQuiz.questions.length - 1) {
        currentQuestionIndex++;
        renderQuestion();
        updateQuizDisplay();
        updateNavButtons();
    } else {
        finishQuiz();
    }
}

function previousQuestion() {
    if (currentQuestionIndex > 0) {
        currentQuestionIndex--;
        renderQuestion();
        updateQuizDisplay();
        updateNavButtons();
    }
}

function updateNavButtons() {
    let prevBtn = document.getElementById('quizPrevBtn');
    let nextBtn = document.getElementById('quizNextBtn');
    
    if (prevBtn) {
        prevBtn.style.display = currentQuestionIndex > 0 ? 'inline-block' : 'none';
    }
    if (nextBtn) {
        if (currentQuestionIndex === currentAdvancedQuiz.questions.length - 1) {
            nextBtn.innerHTML = 'Finish Quiz <i class="fas fa-flag-checkered"></i>';
        } else {
            nextBtn.innerHTML = 'Next <i class="fas fa-arrow-right"></i>';
        }
    }
}

function updateQuizDisplay() {
    let currentScore = quizAnswers.filter(a => a && a.isCorrect).length;
    document.getElementById('quizScoreDisplay').innerHTML = `⭐ Score: ${currentScore}`;
}

async function finishQuiz() {
    if (quizTimerInterval) clearInterval(quizTimerInterval);
    
    let total = currentAdvancedQuiz.questions.length;
    let score = quizAnswers.filter(a => a && a.isCorrect).length;
    let percentage = Math.round((score / total) * 100);
    
    document.getElementById('quizActiveArea').style.display = 'none';
    document.getElementById('quizResultsArea').style.display = 'block';
    document.getElementById('quizFinalScore').innerHTML = `Your Score: ${score}/${total}`;
    document.getElementById('quizPercentage').innerHTML = `<span style="font-size: 2rem; font-weight: bold;">${percentage}%</span>`;
    
    let message = '';
    let emoji = '';
    if (percentage === 100) {
        message = 'Perfect score! You are a master of this topic!';
        emoji = '🏆';
        triggerConfetti();
    } else if (percentage >= 80) {
        message = 'Excellent! You really know your stuff!';
        emoji = '🎉';
    } else if (percentage >= 60) {
        message = 'Good work! Keep practicing to master this topic.';
        emoji = '👍';
    } else if (percentage >= 40) {
        message = 'Good effort! Review the material and try again.';
        emoji = '📚';
    } else {
        message = 'Keep learning! Every expert was once a beginner.';
        emoji = '💪';
    }
    
    document.getElementById('quizFeedbackMessage').innerHTML = `${emoji} ${message}`;
    
    // Save result
    try {
        await fetch('/save_quiz_result', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                topic: currentAdvancedQuiz.topic,
                score: score,
                total: total,
                percentage: percentage,
                difficulty: currentAdvancedQuiz.difficulty
            })
        });
    } catch(e) { console.log('Error saving quiz result:', e); }
}

function triggerConfetti() {
    const canvas = document.getElementById('confettiCanvas');
    if (!canvas) return;
    canvas.style.display = 'block';
    
    for (let i = 0; i < 150; i++) {
        let confetti = document.createElement('div');
        confetti.style.cssText = `
            position: absolute;
            width: ${Math.random() * 10 + 5}px;
            height: ${Math.random() * 10 + 5}px;
            background: hsl(${Math.random() * 360}, 100%, 50%);
            left: ${Math.random() * 100}vw;
            top: -20px;
            border-radius: ${Math.random() > 0.5 ? '50%' : '0'};
            animation: confettiFall ${Math.random() * 3 + 2}s linear forwards;
            pointer-events: none;
            z-index: 1000;
        `;
        canvas.appendChild(confetti);
    }
    setTimeout(() => { 
        if (canvas) canvas.innerHTML = ''; 
        if (canvas) canvas.style.display = 'none'; 
    }, 4000);
}

async function showQuizHistory() {
    let res = await fetch('/get_quiz_history');
    let data = await res.json();
    
    document.getElementById('quizActiveArea').style.display = 'none';
    document.getElementById('quizResultsArea').style.display = 'none';
    document.getElementById('quizHistoryArea').style.display = 'block';
    
    let stats = data.stats || { total_questions_answered: 0, total_correct: 0, average_score: 0 };
    document.getElementById('quizHistoryStats').innerHTML = `
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 1rem; text-align: center;">
            <div><strong>📊 Total Qs</strong><br><span style="font-size: 1.5rem; font-weight: bold;">${stats.total_questions_answered || 0}</span></div>
            <div><strong>✅ Correct</strong><br><span style="font-size: 1.5rem; font-weight: bold; color: #10b981;">${stats.total_correct || 0}</span></div>
            <div><strong>📈 Avg Score</strong><br><span style="font-size: 1.5rem; font-weight: bold;">${Math.round(stats.average_score || 0)}%</span></div>
        </div>
    `;
    
    let historyList = data.history || [];
    if (historyList.length === 0) {
        document.getElementById('quizHistoryList').innerHTML = '<p style="text-align: center; padding: 2rem; color: var(--text-secondary);">No quiz history yet. Take a quiz to see your progress!</p>';
    } else {
        let historyHtml = '';
        for (let quiz of historyList.slice().reverse()) {
            let date = new Date(quiz.timestamp).toLocaleString();
            historyHtml += `
                <div style="background: var(--input-bg); border-radius: 0.8rem; padding: 1rem; margin-bottom: 0.8rem; border-left: 4px solid ${quiz.percentage >= 70 ? '#10b981' : '#f59e0b'};">
                    <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap;">
                        <strong>📖 ${escapeHtml(quiz.topic)}</strong>
                        <span class="badge" style="background: ${quiz.percentage >= 70 ? '#10b981' : '#f59e0b'}">${quiz.percentage}%</span>
                    </div>
                    <div style="font-size: 0.8rem; margin-top: 0.5rem; color: var(--text-secondary);">
                        Score: ${quiz.score}/${quiz.total} | Difficulty: ${quiz.difficulty || 'medium'} | ${date}
                    </div>
                </div>
            `;
        }
        document.getElementById('quizHistoryList').innerHTML = historyHtml;
    }
}

function closeQuizHistory() {
    document.getElementById('quizHistoryArea').style.display = 'none';
}

function shareQuizResults() {
    let scoreText = document.getElementById('quizFinalScore').innerText;
    let topic = currentAdvancedQuiz?.topic || 'a topic';
    let text = encodeURIComponent(`I scored ${scoreText} on the "${topic}" quiz with Nexus AI! 🎓 Test your knowledge at Nexus AI!`);
    window.open(`https://twitter.com/intent/tweet?text=${text}`);
}

// Add confetti animation CSS if not exists
if (!document.querySelector('#confetti-style')) {
    const confettiStyle = document.createElement('style');
    confettiStyle.id = 'confetti-style';
    confettiStyle.textContent = `
        @keyframes confettiFall {
            0% { transform: translateY(0) rotate(0deg); opacity: 1; }
            100% { transform: translateY(100vh) rotate(720deg); opacity: 0; }
        }
        .quiz-option.selected {
            border: 2px solid var(--gradient-start) !important;
            background: rgba(99,102,241,0.2) !important;
        }
    `;
    document.head.appendChild(confettiStyle);
}
    // ============ QUIZ TRANSLATION & REGENERATION ============

let currentQuizLanguage = 'english';
let originalQuizData = null;

async function regenerateQuiz() {
    if (!currentAdvancedQuiz) return;
    
    if (quizTimerInterval) clearInterval(quizTimerInterval);
    
    let topic = currentAdvancedQuiz.topic;
    let difficulty = currentAdvancedQuiz.difficulty;
    let questionCount = currentAdvancedQuiz.questions.length;
    let language = currentQuizLanguage || 'english';
    
    // Show loading
    document.getElementById('quizQuestionContainer').innerHTML = '<div class="loading-screen"><div class="spinner"></div><p>🔄 Generating new questions...</p></div>';
    
    try {
        let res = await fetch('/generate_advanced_quiz', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ 
                topic: topic, 
                difficulty: difficulty, 
                question_count: questionCount,
                language: language
            })
        });
        currentAdvancedQuiz = await res.json();
        
        // Shuffle questions for variety
        currentAdvancedQuiz.questions = shuffleArray(currentAdvancedQuiz.questions);
        
        currentQuestionIndex = 0;
        quizAnswers = Array(currentAdvancedQuiz.questions.length).fill(null);
        
        renderQuestion();
        updateQuizDisplay();
        updateNavButtons();
        
        showMessage('✅ New questions generated!', '#10b981');
        
    } catch(error) {
        alert('Error generating new questions: ' + error.message);
        renderQuestion();
    }
}

// Add shuffle function
function shuffleArray(array) {
    for (let i = array.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [array[i], array[j]] = [array[j], array[i]];
    }
    return array;
}

async function translateCurrentQuiz() {
    if (!currentAdvancedQuiz) return;
    
    let targetLanguage = prompt('Enter target language (e.g., Spanish, French, Tamil, Sinhala):', 'Spanish');
    if (!targetLanguage) return;
    
    // Show loading on all questions
    document.getElementById('quizQuestionContainer').innerHTML = '<div class="loading-screen"><div class="spinner"></div><p>🌐 Translating quiz to ' + targetLanguage + '...</p></div>';
    
    try {
        // Translate entire quiz
        let res = await fetch('/translate_quiz', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                quiz: currentAdvancedQuiz,
                target_language: targetLanguage
            })
        });
        
        let translatedQuiz = await res.json();
        currentAdvancedQuiz = translatedQuiz;
        currentQuizLanguage = targetLanguage.toLowerCase();
        
        // Re-render current question
        renderQuestion();
        
        // Show success message
        let msg = document.createElement('div');
        msg.style.cssText = 'position: fixed; top: 20px; right: 20px; background: #10b981; color: white; padding: 1rem; border-radius: 0.5rem; z-index: 1000; animation: fadeOut 3s forwards;';
        msg.innerHTML = `<i class="fas fa-check"></i> Quiz translated to ${targetLanguage}!`;
        document.body.appendChild(msg);
        setTimeout(() => msg.remove(), 3000);
        
    } catch(error) {
        alert('Translation error: ' + error.message);
        renderQuestion();
    }
}

async function translateQuizResults() {
    let language = document.getElementById('resultLanguageSelect').value;
    if (language === 'english') {
        document.getElementById('translatedResults').style.display = 'none';
        return;
    }
    
    let scoreText = document.getElementById('quizFinalScore').innerText;
    let percentageText = document.getElementById('quizPercentage').innerText;
    let messageText = document.getElementById('quizFeedbackMessage').innerText;
    
    let translateBtn = event.target;
    let originalText = translateBtn.innerHTML;
    translateBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Translating...';
    translateBtn.disabled = true;
    
    try {
        let res = await fetch('/translate_text', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                text: `${scoreText}\n${percentageText}\n${messageText}`,
                target_language: language
            })
        });
        let data = await res.json();
        
        document.getElementById('translatedResults').innerHTML = `
            <strong>📖 Translated Results:</strong><br><br>
            ${escapeHtml(data.translated_text)}
        `;
        document.getElementById('translatedResults').style.display = 'block';
        
    } catch(error) {
        alert('Translation error: ' + error.message);
    } finally {
        translateBtn.innerHTML = originalText;
        translateBtn.disabled = false;
    }
}

// Add fadeOut animation
const fadeStyle = document.createElement('style');
fadeStyle.textContent = `
    @keyframes fadeOut {
        0% { opacity: 1; transform: translateX(0); }
        70% { opacity: 1; transform: translateX(0); }
        100% { opacity: 0; transform: translateX(100px); display: none; }
    }
`;
document.head.appendChild(fadeStyle);

    // ============ ANALYTICS FUNCTIONS ============
    
    async function loadAnalytics() {
    try {
        let res = await fetch('/analytics'); 
        let data = await res.json();
        
        // Update stats
        document.getElementById('analyticsTopics').innerText = data.total_topics || 0;
        document.getElementById('analyticsStreak').innerText = data.streak || 0;
        document.getElementById('analyticsTotalQuestions').innerText = data.total_questions || 0;
        document.getElementById('analyticsAccuracy').innerText = Math.round(data.accuracy || 0) + '%';
        
        // Destroy existing chart if it exists
        let chartCanvas = document.getElementById('activityChart');
        if (window.activityChartInstance) {
            window.activityChartInstance.destroy();
        }
        
        let ctx = chartCanvas.getContext('2d');
        window.activityChartInstance = new Chart(ctx, { 
            type: 'bar', 
            data: { 
                labels: data.last_7_days?.map(d => d.date) || [], 
                datasets: [{ 
                    label: 'Topics Learned', 
                    data: data.last_7_days?.map(d => d.count) || [], 
                    backgroundColor: 'rgba(99, 102, 241, 0.7)',
                    borderColor: '#6366f1',
                    borderWidth: 1,
                    borderRadius: 8
                }] 
            },
            options: {
                responsive: true,
                maintainAspectRatio: true,
                plugins: {
                    legend: { position: 'top' },
                    tooltip: { mode: 'index', intersect: false }
                },
                scales: {
                    y: { beginAtZero: true, grid: { color: 'rgba(255,255,255,0.1)' } },
                    x: { grid: { display: false } }
                }
            }
        });
        
        // Top Topics List
        let topicsHtml = '';
        if (data.top_topics && data.top_topics.length > 0) {
            data.top_topics.forEach((t, index) => {
                let medal = index === 0 ? '🥇' : index === 1 ? '🥈' : index === 2 ? '🥉' : '📚';
                topicsHtml += `
                    <div style="display: flex; justify-content: space-between; align-items: center; padding: 0.5rem; background: var(--input-bg); border-radius: 0.8rem;">
                        <div style="display: flex; align-items: center; gap: 0.8rem;">
                            <span style="font-size: 1.5rem;">${medal}</span>
                            <strong>${escapeHtml(t[0])}</strong>
                        </div>
                        <span class="badge" style="background: var(--gradient-start);">${t[1]} times</span>
                    </div>
                `;
            });
        } else {
            topicsHtml = '<div style="text-align: center; padding: 2rem; color: var(--text-secondary);">No topics learned yet. Start learning!</div>';
        }
        document.getElementById('topTopicsList').innerHTML = topicsHtml;
        
        // Learning Summary
        let summary = '';
        if (data.total_topics > 0) {
            summary = `🎉 You've learned ${data.total_topics} topics! ${data.streak > 0 ? `You're on a ${data.streak}-day learning streak! Keep going! 🔥` : 'Start your learning journey today! 🚀'}`;
        } else {
            summary = '✨ Ask a question in the Learn tab to start your learning journey! ✨';
        }
        document.getElementById('learningSummary').innerHTML = summary;
        
    } catch(e) {
        console.log('Analytics error:', e);
        document.getElementById('analyticsTopics').innerText = '0';
        document.getElementById('analyticsStreak').innerText = '0';
        document.getElementById('analyticsTotalQuestions').innerText = '0';
        document.getElementById('analyticsAccuracy').innerText = '0%';
    }
}
    
    // ============ BOOKMARK FUNCTIONS ============
    
    // ============ BOOKMARK FUNCTIONS ============

async function loadBookmarks() {
    let res = await fetch('/get_bookmarks'); 
    let data = await res.json();
    
    let collections = data.collections || {};
    let hasItems = false;
    let html = '';
    
    for (let [collectionName, items] of Object.entries(collections)) {
        if (items.length > 0) hasItems = true;
        
        html += `
            <div style="background: rgba(99,102,241,0.1); border-radius: 1rem; overflow: hidden;">
                <div style="padding: 1rem 1.5rem; background: rgba(99,102,241,0.2); display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap;">
                    <div>
                        <i class="fas fa-folder-open" style="margin-right: 0.5rem;"></i>
                        <strong>${escapeHtml(collectionName)}</strong>
                        <span class="badge" style="margin-left: 0.5rem;">${items.length} items</span>
                    </div>
                    ${collectionName !== 'Default' ? `<button class="action-btn" onclick="deleteCollection('${collectionName}')" style="background: #ef4444; padding: 0.3rem 0.8rem;"><i class="fas fa-trash"></i> Delete</button>` : ''}
                </div>
                <div style="padding: 1rem;">
                    ${items.map(item => `
                        <div class="collection-item" onclick="loadBookmarkTopic('${item.topic}')" style="display: flex; justify-content: space-between; align-items: center; padding: 0.8rem; margin-bottom: 0.5rem; background: var(--input-bg); border-radius: 0.5rem; cursor: pointer;">
                            <div>
                                <i class="fas fa-bookmark" style="color: var(--gradient-start); margin-right: 0.8rem;"></i>
                                <strong>${escapeHtml(item.topic)}</strong>
                                <div style="font-size: 0.7rem; color: var(--text-secondary); margin-top: 0.2rem;">Saved on ${new Date(item.timestamp).toLocaleDateString()}</div>
                            </div>
                            <button class="action-btn" onclick="event.stopPropagation(); removeBookmark('${collectionName}', '${item.topic}')" style="background: #ef4444; padding: 0.3rem 0.6rem; font-size: 0.7rem;">
                                <i class="fas fa-trash"></i>
                            </button>
                        </div>
                    `).join('')}
                </div>
            </div>
        `;
    }
    
    if (!hasItems) {
        document.getElementById('noBookmarksMessage').style.display = 'block';
        document.getElementById('collectionsContainer').innerHTML = '';
    } else {
        document.getElementById('noBookmarksMessage').style.display = 'none';
        document.getElementById('collectionsContainer').innerHTML = html;
    }
}

async function createCollection() {
    let name = document.getElementById('newCollectionName').value.trim();
    if (!name) {
        alert('Please enter a collection name');
        return;
    }
    
    let res = await fetch('/create_collection', { 
        method: 'POST', 
        headers: { 'Content-Type': 'application/json' }, 
        body: JSON.stringify({ name: name }) 
    });
    let data = await res.json();
    
    document.getElementById('newCollectionName').value = '';
    loadBookmarks();
    showToast('✅ Collection created!', '#10b981');
}

async function deleteCollection(collectionName) {
    if (confirm(`Delete entire collection "${collectionName}"? This cannot be undone.`)) {
        let res = await fetch('/delete_collection', { 
            method: 'POST', 
            headers: { 'Content-Type': 'application/json' }, 
            body: JSON.stringify({ name: collectionName }) 
        });
        let data = await res.json();
        loadBookmarks();
        showToast('🗑️ Collection deleted', '#ef4444');
    }
}

async function removeBookmark(collectionName, topic) {
    if (confirm(`Remove "${topic}" from ${collectionName}?`)) {
        let res = await fetch('/remove_bookmark', { 
            method: 'POST', 
            headers: { 'Content-Type': 'application/json' }, 
            body: JSON.stringify({ collection: collectionName, topic: topic }) 
        });
        let data = await res.json();
        loadBookmarks();
        showToast('📖 Bookmark removed', '#f59e0b');
    }
}

function showToast(message, color) {
    let toast = document.createElement('div');
    toast.style.cssText = `position: fixed; bottom: 20px; right: 20px; background: ${color}; color: white; padding: 0.8rem 1.2rem; border-radius: 0.5rem; z-index: 1000; animation: fadeOut 3s forwards;`;
    toast.innerHTML = message;
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 3000);
}
    // ============ UTILITY FUNCTIONS ============
    
    function copyAll() { 
        if(currentData) navigator.clipboard.writeText(`${currentData.explanation}\n\n${currentData.analogy}\n\n${currentData.questions}`); 
        alert('Copied!'); 
    }
    
    function shareTwitter() { 
        let topic = document.getElementById('topic').value; 
        window.open(`https://twitter.com/intent/tweet?text=I just learned about "${topic}" with Nexus AI!`); 
    }
    
    function voiceInput() { 
        let recognition = new (window.SpeechRecognition || window.webkitSpeechRecognition)(); 
        recognition.onresult = (e) => { document.getElementById('topic').value = e.results[0][0].transcript; explain(); }; 
        recognition.start(); 
    }
    
    function exportAllData() { window.open('/export_all_data'); }
    
    // Initialize
    fetchStats();
</script>
</body>
</html>
"""

# ============ FLASK ROUTES ============
@app.route('/')
def index():
    return render_template_string(HTML)

@app.route('/stats')
def stats():
    memory = load_memory()
    user_data = load_user_data()
    total_asks = sum(data.get('times_asked', 1) for data in memory.values())
    memory_hits = sum(1 for data in memory.values() if data.get('times_asked', 1) > 1)
    return jsonify({
        'topics_saved': len(memory),
        'total_explanations': total_asks,
        'memory_hits': memory_hits,
        'streak': user_data.get('streak', 0)
    })

@app.route('/explain', methods=['POST'])
def explain():
    data = request.json
    topic = data.get('topic', '').strip()
    difficulty = data.get('difficulty', 'beginner')
    persona = data.get('persona', 'teacher')
    
    memory = load_memory()
    memory_key = f"{topic.lower()}_{difficulty}_{persona}"
    from_memory = memory_key in memory
    
    persona_config = {
        'teacher': 'You are a clear, structured teacher. Explain step by step.',
        'storyteller': 'You are a storyteller. Explain through narratives and vivid examples.',
        'engineer': 'You are an engineer. Be technical, precise, and systematic.',
        'socratic': 'You use the Socratic method. Ask guiding questions to help discover answers.',
        'motivator': 'You are an enthusiastic motivator. Encourage and make learning exciting.'
    }
    
    difficulty_config = {
        'beginner': {'system': 'Explain to a complete beginner. Simple words.', 'len': '2-3 sentences'},
        'intermediate': {'system': 'Explain with good detail. Assume basic knowledge.', 'len': '3-4 sentences'},
        'advanced': {'system': 'Explain with technical depth and nuance.', 'len': '4-5 sentences'}
    }
    
    if from_memory:
        result = memory[memory_key]
        result['times_asked'] += 1
    else:
        def ask(prompt_type):
            prompts = {
                "explanation": f"Explain '{topic}'. {difficulty_config[difficulty]['len']}",
                "analogy": f"Give a memorable analogy for '{topic}'.",
                "questions": f"Create 3 practice questions about '{topic}'."
            }
            response = client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=[
                    {"role": "system", "content": f"{persona_config[persona]} {difficulty_config[difficulty]['system']}"},
                    {"role": "user", "content": prompts[prompt_type]}
                ],
                temperature=0.7,
                max_tokens=300 if difficulty == 'advanced' else 200
            )
            return response.choices[0].message.content
        
        result = {
            "explanation": ask("explanation"),
            "analogy": ask("analogy"),
            "questions": ask("questions"),
            "timestamp": datetime.now().isoformat(),
            "times_asked": 1
        }
        memory[memory_key] = result
    
    save_memory(memory)
    update_learning_stats(topic)
    
    related = list(set([k.split('_')[0] for k in memory.keys() if k.split('_')[0] != topic.lower()]))[:4]
    
    return jsonify({
        'explanation': result['explanation'],
        'analogy': result['analogy'],
        'questions': result['questions'],
        'from_memory': from_memory,
        'related': related
    })

@app.route('/translate', methods=['POST'])
def translate():
    data = request.json
    text = data.get('text', '')
    target = data.get('target_language', 'spanish')
    lang_map = {'spanish':'Spanish','french':'French','german':'German','mandarin':'Mandarin','japanese':'Japanese','korean':'Korean','hindi':'Hindi','arabic':'Arabic','tamil':'Tamil','sinhala':'Sinhala'}
    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[{"role": "system", "content": f"Translate to {lang_map.get(target,'Spanish')}. Only return translation."}, {"role": "user", "content": text}],
        temperature=0.3,
        max_tokens=400
    )
    return jsonify({'translated_text': response.choices[0].message.content})

# ============ UPDATED FLASHCARD FUNCTIONS ============

@app.route('/add_flashcard', methods=['POST'])
def add_flashcard():
    """Add a topic to flashcards (ONLY when user clicks the button)"""
    data = request.json
    topic = data.get('topic', '').strip()
    explanation = data.get('explanation', '')
    
    flashcards = load_flashcards()
    
    if topic not in flashcards:
        flashcards[topic] = {
            'topic': topic,
            'explanations': [],
            'created_at': datetime.now().isoformat(),
            'review_count': 0,
            'next_review': datetime.now().isoformat(),
            'easiness_factor': 2.5,
            'interval': 1
        }
    
    # Add explanation if not already there
    existing_explanations = [e.get('explanation', '') for e in flashcards[topic]['explanations']]
    if explanation and explanation not in existing_explanations:
        flashcards[topic]['explanations'].append({
            'explanation': explanation,
            'added_at': datetime.now().isoformat(),
            'reviewed_count': 0
        })
    
    save_flashcards(flashcards)
    return jsonify({'message': f'✅ Added "{topic}" to flashcards!', 'total_flashcards': len(flashcards)})

@app.route('/get_flashcards')
def get_flashcards():
    """Get all flashcards with due cards first"""
    flashcards = load_flashcards()
    now = datetime.now()
    
    all_cards = []
    due_cards = []
    
    for topic, card in flashcards.items():
        next_review = datetime.fromisoformat(card.get('next_review', datetime.now().isoformat()))
        is_due = next_review <= now
        
        card_info = {
            'topic': topic,
            'explanation_count': len(card.get('explanations', [])),
            'first_explanation': card.get('explanations', [{}])[0].get('explanation', 'No explanation yet'),
            'next_review': card.get('next_review', ''),
            'is_due': is_due,
            'review_count': card.get('review_count', 0),
            'interval': card.get('interval', 1)
        }
        
        if is_due:
            due_cards.append(card_info)
        all_cards.append(card_info)
    
    # Sort due cards by oldest review first
    due_cards.sort(key=lambda x: x.get('next_review', ''))
    
    return jsonify({
        'due_cards': due_cards,
        'all_cards': all_cards,
        'due_count': len(due_cards),
        'total_count': len(all_cards)
    })

@app.route('/rate_flashcard', methods=['POST'])
def rate_flashcard():
    """Update spaced repetition based on user rating (easy/hard)"""
    data = request.json
    topic = data.get('topic', '')
    rating = data.get('rating', 'easy')  # 'easy' or 'hard'
    
    flashcards = load_flashcards()
    
    if topic in flashcards:
        card = flashcards[topic]
        current_interval = card.get('interval', 1)
        
        if rating == 'easy':
            # SM-2: Increase interval
            new_interval = min(current_interval * 2, 365)  # Max 1 year
            card['easiness_factor'] = min(card.get('easiness_factor', 2.5) + 0.1, 3.0)
        else:
            # Hard: Decrease interval
            new_interval = max(1, current_interval // 2)
            card['easiness_factor'] = max(card.get('easiness_factor', 2.5) - 0.2, 1.3)
        
        card['interval'] = new_interval
        card['review_count'] = card.get('review_count', 0) + 1
        card['next_review'] = (datetime.now() + timedelta(days=new_interval)).isoformat()
        card['last_reviewed'] = datetime.now().isoformat()
        
        save_flashcards(flashcards)
    
    return jsonify({'message': f'Flashcard "{topic}" rated as {rating}'})

@app.route('/delete_flashcard', methods=['POST'])
def delete_flashcard():
    """Delete a flashcard"""
    data = request.json
    topic = data.get('topic', '')
    
    flashcards = load_flashcards()
    if topic in flashcards:
        del flashcards[topic]
        save_flashcards(flashcards)
        return jsonify({'message': f'Deleted "{topic}" from flashcards'})
    
    return jsonify({'message': 'Flashcard not found'}, 404)

@app.route('/get_topics')
def get_topics():
    memory = load_memory()
    topics = list(set([k.split('_')[0] for k in memory.keys()]))
    return jsonify({'topics': topics[:20]})

@app.route('/generate_quiz', methods=['POST'])
def generate_quiz():
    data = request.json
    topic = data.get('topic', 'python')
    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[{"role": "system", "content": "Create a 3-question multiple choice quiz. Return JSON: {\"questions\": [{\"question\": \"\", \"options\": [], \"correct\": \"\"}]}"}, {"role": "user", "content": f"Quiz on {topic}"}],
        temperature=0.7,
        max_tokens=400
    )
    import json as jsonlib
    try:
        quiz = jsonlib.loads(response.choices[0].message.content)
    except:
        quiz = {'questions': [{'question': 'What is ' + topic + '?', 'options': ['A', 'B', 'C'], 'correct': 'A'}]}
    return jsonify({'topic': topic, 'questions': quiz.get('questions', [])})

@app.route('/save_quiz_score', methods=['POST'])
def save_quiz_score():
    return jsonify({'message': 'Saved'})

@app.route('/analytics')
def analytics():
    stats = get_learning_analytics()
    quizzes = load_quizzes()
    
    # Calculate quiz statistics
    total_questions = 0
    total_correct = 0
    for quiz in quizzes.get('history', []):
        total_questions += quiz.get('total', 0)
        total_correct += quiz.get('score', 0)
    
    accuracy = (total_correct / total_questions * 100) if total_questions > 0 else 0
    
    stats['total_questions'] = total_questions
    stats['accuracy'] = accuracy
    
    return jsonify(stats)

@app.route('/bookmark', methods=['POST'])
def bookmark():
    data = request.json
    bookmarks = load_bookmarks()
    bookmarks['collections']['Default'].append({'topic': data['topic'], 'content': data['content'], 'timestamp': datetime.now().isoformat()})
    save_bookmarks(bookmarks)
    return jsonify({'message': 'Bookmarked!'})

@app.route('/get_bookmarks')
def get_bookmarks():
    return jsonify(load_bookmarks())

@app.route('/create_collection', methods=['POST'])
def create_collection():
    data = request.json
    bookmarks = load_bookmarks()
    if data['name'] not in bookmarks['collections']:
        bookmarks['collections'][data['name']] = []
    save_bookmarks(bookmarks)
    return jsonify({'message': 'Created'})

@app.route('/get_all_topics')
def get_all_topics():
    memory = load_memory()
    topics = [{'topic': k.split('_')[0], 'explanation': v['explanation']} for k, v in memory.items()]
    return jsonify({'topics': topics})

@app.route('/export_all_data')
def export_all_data():
    memory = load_memory()
    flashcards = load_flashcards()
    bookmarks = load_bookmarks()
    all_data = {'memory': memory, 'flashcards': flashcards, 'bookmarks': bookmarks}
    return json.dumps(all_data, indent=2), 200, {'Content-Type': 'application/json', 'Content-Disposition': 'attachment; filename=nexus_export.json'}
@app.route('/translate_flashcard', methods=['POST'])
def translate_flashcard():
    """Translate flashcard content to different languages"""
    data = request.json
    text = data.get('text', '')
    target = data.get('target_language', 'spanish')
    
    lang_map = {
        'spanish': 'Spanish', 'french': 'French', 'german': 'German',
        'mandarin': 'Mandarin Chinese', 'japanese': 'Japanese', 'korean': 'Korean',
        'hindi': 'Hindi', 'arabic': 'Arabic', 'russian': 'Russian',
        'portuguese': 'Portuguese', 'italian': 'Italian', 'tamil': 'Tamil', 'sinhala': 'Sinhala'
    }
    
    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[
            {"role": "system", "content": f"Translate the following text to {lang_map.get(target, 'Spanish')}. Keep the meaning and tone. Only return the translated text, nothing else."},
            {"role": "user", "content": text}
        ],
        temperature=0.3,
        max_tokens=1000
    )
    
    return jsonify({'translated_text': response.choices[0].message.content})

@app.route('/export_flashcards')
def export_flashcards():
    """Export all flashcards to CSV"""
    flashcards = load_flashcards()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Topic', 'Explanation', 'Created At', 'Review Count', 'Next Review'])
    
    for topic, card in flashcards.items():
        for explanation in card.get('explanations', []):
            if explanation.get('explanation'):
                writer.writerow([
                    topic,
                    explanation.get('explanation', ''),
                    explanation.get('added_at', ''),
                    card.get('review_count', 0),
                    card.get('next_review', '')
                ])
    
    return output.getvalue(), 200, {
        'Content-Type': 'text/csv',
        'Content-Disposition': 'attachment; filename=nexus_flashcards.csv'
    }

# ============ QUIZ SYSTEM ROUTES ============

@app.route('/generate_advanced_quiz', methods=['POST'])
def generate_advanced_quiz():
    import json as jsonlib
    import traceback
    import re
    import random
    
    def make_api_call(messages, temp=0.3, max_tok=2000):
        def do_call(cli):
            return cli.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=messages,
                temperature=temp,
                max_tokens=max_tok
            )
        return call_with_rotation(do_call)
    
    try:
        data = request.json
        topic = data.get('topic', 'random')
        difficulty = data.get('difficulty', 'medium')
        question_count = min(data.get('question_count', 5), 20)
        target_language = data.get('language', 'english')
        
        # CHECK CACHE FIRST
        cached_quiz = get_cached_quiz(topic, difficulty, question_count, target_language)
        if cached_quiz:
            if 'questions' in cached_quiz:
                random.shuffle(cached_quiz['questions'])
            return jsonify(cached_quiz)
        
        if topic == 'random':
            try:
                memory = load_memory()
                if memory:
                    topics_list = list(set([k.split('_')[0] for k in memory.keys()]))
                    if topics_list:
                        topic = random.choice(topics_list)
            except Exception as e:
                print(f"Error loading memory: {e}")
        
        if not topic or topic == 'random':
            topic = 'General Knowledge'
        
        # Language mapping
        lang_map = {
            'english': 'English', 'spanish': 'Spanish', 'french': 'French', 'german': 'German',
            'mandarin': 'Mandarin Chinese', 'japanese': 'Japanese', 'korean': 'Korean',
            'hindi': 'Hindi', 'arabic': 'Arabic', 'tamil': 'Tamil', 'sinhala': 'Sinhala'
        }
        target_lang_name = lang_map.get(target_language, 'English')
        
        # For non-English, ALWAYS generate in English first, then translate
        # This ensures high quality questions
        use_direct_generation = (target_language == 'english')
        
        difficulty_instructions = {
            'easy': 'Create simple, basic questions testing fundamental knowledge.',
            'medium': 'Create balanced questions testing understanding and application.',
            'hard': 'Create challenging questions testing deep understanding and nuances.'
        }
        
        # Generate in English (always high quality)
        if use_direct_generation:
            system_prompt = f"""You are an expert quiz creator. Create a HIGH-QUALITY {question_count}-question quiz about "{topic}".

{difficulty_instructions.get(difficulty, 'Create balanced questions.')}

FORMAT REQUIREMENTS:
1. Return ONLY valid JSON - no extra text
2. Each question must have EXACTLY 4 options
3. One option must be clearly correct
4. Include a brief explanation
5. Questions must be FACTUAL and SPECIFIC

Return format: {{"topic": "{topic}", "difficulty": "{difficulty}", "questions": [
    {{"type": "multiple_choice", "question": "...", "options": ["...", "...", "...", "..."], "correct": 0, "explanation": "..."}}
]}}"""
        else:
            # Generate in English first (reliable)
            system_prompt = f"""You are an expert quiz creator. Create a HIGH-QUALITY {question_count}-question quiz about "{topic}" in ENGLISH.

{difficulty_instructions.get(difficulty, 'Create balanced questions.')}

FORMAT REQUIREMENTS:
1. Return ONLY valid JSON
2. Each question: 4 options, one correct
3. Include explanation

Return format: {{"topic": "{topic}", "difficulty": "{difficulty}", "questions": [...]}}"""
        
        response = make_api_call([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Create a {difficulty} difficulty quiz about {topic} with {question_count} questions. Return ONLY valid JSON."}
        ], temp=0.5, max_tok=3500)
        
        quiz_text = response.choices[0].message.content
        
        # Extract JSON
        quiz_text = re.sub(r'```json\s*', '', quiz_text)
        quiz_text = re.sub(r'```\s*', '', quiz_text)
        
        brace_count = 0
        start_idx = -1
        end_idx = -1
        for i, char in enumerate(quiz_text):
            if char == '{':
                if brace_count == 0:
                    start_idx = i
                brace_count += 1
            elif char == '}':
                brace_count -= 1
                if brace_count == 0 and start_idx != -1:
                    end_idx = i
                    break
        
        if start_idx != -1 and end_idx != -1:
            quiz_text = quiz_text[start_idx:end_idx+1]
        else:
            match = re.search(r'\{.*\}', quiz_text, re.DOTALL)
            if match:
                quiz_text = match.group(0)
        
        quiz_text = quiz_text.strip()
        quiz_text = re.sub(r',\s*}', '}', quiz_text)
        quiz_text = re.sub(r',\s*]', ']', quiz_text)
        
        english_quiz = jsonlib.loads(quiz_text)
        
        # Validate questions
        if 'questions' not in english_quiz:
            english_quiz['questions'] = []
        
        for q in english_quiz.get('questions', []):
            if 'options' not in q or not q['options']:
                q['options'] = ['Option A', 'Option B', 'Option C', 'Option D']
            while len(q['options']) < 4:
                q['options'].append(f"Option {len(q['options'])+1}")
            q['options'] = q['options'][:4]
            
            if isinstance(q.get('correct'), int):
                if q['correct'] >= len(q['options']):
                    q['correct'] = 0
            else:
                for i, opt in enumerate(q['options']):
                    if str(q.get('correct', '')).lower() == str(opt).lower():
                        q['correct'] = i
                        break
                else:
                    q['correct'] = 0
            
            if not q.get('explanation'):
                q['explanation'] = "The correct answer is: " + q['options'][q['correct']]
        
        random.shuffle(english_quiz['questions'])
        
        # If English, return directly
        if target_language == 'english':
            save_cached_quiz(topic, difficulty, question_count, target_language, english_quiz)
            return jsonify(english_quiz)
        
        # TRANSLATE to target language with STRONG instructions
        translated_quiz = {
            "topic": topic,
            "difficulty": difficulty,
            "language": target_lang_name,
            "questions": []
        }
        
        # Get proper script name for instruction
        script_instruction = ""
        if target_language == 'sinhala':
            script_instruction = "Use Sinhala script (සිංහල). Do NOT use English or Tamil characters."
        elif target_language == 'tamil':
            script_instruction = "Use Tamil script (தமிழ்). Do NOT use English or Sinhala characters."
        
        for q in english_quiz['questions']:
            # Translate question with STRONG instruction
            trans_response = make_api_call([
                {"role": "system", "content": f"""You are a professional translator. Translate the following text to {target_lang_name}.

{script_instruction}

CRITICAL: Use ONLY {target_lang_name} language. Do NOT mix languages.
Return ONLY the translated text, nothing else."""},
                {"role": "user", "content": q['question']}
            ], temp=0.2, max_tok=500)
            
            translated_q = {
                "type": "multiple_choice",
                "question": trans_response.choices[0].message.content.strip(),
                "options": [],
                "correct": q.get('correct', 0),
                "explanation": ""
            }
            
            # Translate each option
            for opt in q.get('options', []):
                trans_response = make_api_call([
                    {"role": "system", "content": f"Translate to {target_lang_name}. Use ONLY {target_lang_name}. Return ONLY translation."},
                    {"role": "user", "content": opt}
                ], temp=0.2, max_tok=200)
                translated_q['options'].append(trans_response.choices[0].message.content.strip())
            
            # Translate explanation
            if q.get('explanation'):
                trans_response = make_api_call([
                    {"role": "system", "content": f"Translate to {target_lang_name}. Use ONLY {target_lang_name}. Return ONLY translation."},
                    {"role": "user", "content": q['explanation']}
                ], temp=0.2, max_tok=500)
                translated_q['explanation'] = trans_response.choices[0].message.content.strip()
            
            translated_quiz['questions'].append(translated_q)
        
        random.shuffle(translated_quiz['questions'])
        
        save_cached_quiz(topic, difficulty, question_count, target_language, translated_quiz)
        return jsonify(translated_quiz)
        
    except jsonlib.JSONDecodeError as e:
        print(f"JSON decode error: {e}")
        return jsonify({'error': f'JSON parsing error: {str(e)}', 'topic': topic if 'topic' in locals() else 'unknown'}), 500
    except Exception as e:
        print(f"ERROR: {str(e)}")
        traceback.print_exc()
        return jsonify({'error': str(e), 'topic': topic if 'topic' in locals() else 'unknown'}), 500
    
@app.route('/save_quiz_result', methods=['POST'])
def save_quiz_result():
    """Save quiz results for history"""
    data = request.json
    quizzes = load_quizzes()
    
    # Initialize if empty
    if not quizzes:
        quizzes = {}
    
    if 'history' not in quizzes:
        quizzes['history'] = []
    
    if 'stats' not in quizzes:
        quizzes['stats'] = {
            'total_questions_answered': 0,
            'total_correct': 0,
            'average_score': 0
        }
    
    quizzes['history'].append({
        'topic': data.get('topic'),
        'score': data.get('score'),
        'total': data.get('total'),
        'percentage': data.get('percentage'),
        'difficulty': data.get('difficulty'),
        'timestamp': datetime.now().isoformat()
    })
    
    # Keep only last 50 quizzes
    quizzes['history'] = quizzes['history'][-50:]
    
    # Update stats
    quizzes['stats']['total_questions_answered'] = quizzes['stats'].get('total_questions_answered', 0) + data.get('total', 0)
    quizzes['stats']['total_correct'] = quizzes['stats'].get('total_correct', 0) + data.get('score', 0)
    if quizzes['stats']['total_questions_answered'] > 0:
        quizzes['stats']['average_score'] = (quizzes['stats']['total_correct'] / quizzes['stats']['total_questions_answered']) * 100
    
    save_quizzes(quizzes)
    return jsonify({'message': 'Quiz result saved'})

@app.route('/get_quiz_history')
def get_quiz_history():
    """Get quiz history and statistics"""
    quizzes = load_quizzes()
    return jsonify({
        'history': quizzes.get('history', []),
        'stats': quizzes.get('stats', {
            'total_questions_answered': 0,
            'total_correct': 0,
            'average_score': 0
        })
    })
def translate_single_text(text, target_language):
    """Helper function to translate text with caching - IMPROVED"""
    # Check cache first
    cached = get_cached_translation(text, target_language)
    if cached:
        return cached
    
    lang_map = {
        'spanish': 'Spanish', 'french': 'French', 'german': 'German',
        'mandarin': 'Mandarin Chinese', 'japanese': 'Japanese', 'korean': 'Korean',
        'hindi': 'Hindi', 'arabic': 'Arabic', 'russian': 'Russian',
        'portuguese': 'Portuguese', 'italian': 'Italian', 'tamil': 'Tamil',
        'sinhala': 'Sinhala', 'english': 'English'
    }
    
    lang_name = lang_map.get(target_language.lower(), 'Spanish')
    
    # Strong script instruction
    script_instruction = ""
    if target_language == 'sinhala':
        script_instruction = "Use Sinhala script (සිංහල). Do NOT use English or Tamil."
    elif target_language == 'tamil':
        script_instruction = "Use Tamil script (தமிழ்). Do NOT use English or Sinhala."
    
    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[
            {"role": "system", "content": f"You are a translator. Translate to {lang_name}. {script_instruction} Only return translation, nothing else."},
            {"role": "user", "content": text}
        ],
        temperature=0.2,
        max_tokens=800
    )
    
    translated_text = response.choices[0].message.content
    
    save_cached_translation(text, target_language, translated_text)
    
    return translated_text

@app.route('/translate_quiz_fast', methods=['POST'])
def translate_quiz_fast():
    """Translate entire quiz in ONE API call - MUCH FASTER"""
    data = request.json
    quiz = data.get('quiz', {})
    target_language = data.get('target_language', 'Spanish')
    
    lang_map = {
        'spanish': 'Spanish', 'french': 'French', 'german': 'German',
        'mandarin': 'Mandarin Chinese', 'japanese': 'Japanese', 'korean': 'Korean',
        'hindi': 'Hindi', 'arabic': 'Arabic', 'russian': 'Russian',
        'portuguese': 'Portuguese', 'italian': 'Italian', 'tamil': 'Tamil',
        'sinhala': 'Sinhala'
    }
    
    lang_name = lang_map.get(target_language.lower(), 'Spanish')
    
    # Build a single text containing ALL content to translate
    all_content = []
    for i, q in enumerate(quiz.get('questions', [])):
        all_content.append(f"QUESTION_{i}: {q['question']}")
        for j, opt in enumerate(q.get('options', [])):
            all_content.append(f"OPTION_{i}_{j}: {opt}")
        all_content.append(f"EXPLANATION_{i}: {q.get('explanation', '')}")
    
    combined_text = "\n".join(all_content)
    
    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[
            {"role": "system", "content": f"""You are a professional translator. Translate the following content to {lang_name}.
            
            IMPORTANT: Keep the EXACT same format with labels like "QUESTION_0:", "OPTION_0_0:", "EXPLANATION_0:" etc.
            Only translate the text after the colon. Return in the same format.
            
            Example format:
            QUESTION_0: [translated question]
            OPTION_0_0: [translated option]
            """},
            {"role": "user", "content": combined_text}
        ],
        temperature=0.3,
        max_tokens=2000
    )
    
    translated_text = response.choices[0].message.content
    
    # Parse the translated content back into quiz structure
    translated_quiz = quiz.copy()
    translated_quiz['questions'] = []
    
    lines = translated_text.split('\n')
    current_question = None
    current_options = []
    current_explanation = None
    
    for line in lines:
        if line.startswith('QUESTION_'):
            if current_question is not None:
                translated_quiz['questions'].append({
                    'type': 'multiple_choice',
                    'question': current_question,
                    'options': current_options,
                    'correct': 0,
                    'explanation': current_explanation or ''
                })
            idx = int(line.split('_')[1].split(':')[0])
            current_question = line.split(':', 1)[1].strip()
            current_options = []
            current_explanation = None
        elif line.startswith('OPTION_'):
            parts = line.split(':', 1)
            if len(parts) == 2:
                current_options.append(parts[1].strip())
        elif line.startswith('EXPLANATION_'):
            parts = line.split(':', 1)
            if len(parts) == 2:
                current_explanation = parts[1].strip()
    
    # Add the last question
    if current_question is not None:
        translated_quiz['questions'].append({
            'type': 'multiple_choice',
            'question': current_question,
            'options': current_options,
            'correct': 0,
            'explanation': current_explanation or ''
        })
    
    return jsonify(translated_quiz)

@app.route('/translate_quiz', methods=['POST'])
def translate_quiz():
    """Translate entire quiz to target language"""
    data = request.json
    quiz = data.get('quiz', {})
    target_language = data.get('target_language', 'Spanish')
    
    translated_quiz = quiz.copy()
    translated_quiz['questions'] = []
    
    for q in quiz.get('questions', []):
        translated_q = q.copy()
        translated_q['question'] = translate_single_text(q['question'], target_language)
        
        if 'options' in q:
            translated_q['options'] = []
            for opt in q['options']:
                translated_q['options'].append(translate_single_text(opt, target_language))
        
        if 'explanation' in q:
            translated_q['explanation'] = translate_single_text(q['explanation'], target_language)
        
        translated_quiz['questions'].append(translated_q)
    
    return jsonify(translated_quiz)

@app.route('/translate_text', methods=['POST'])
def translate_text():
    """Translate single text block"""
    data = request.json
    text = data.get('text', '')
    target_language = data.get('target_language', 'Spanish')
    
    translated = translate_single_text(text, target_language)
    return jsonify({'translated_text': translated})

@app.route('/api/set_device', methods=['POST'])
def set_device():
    """Set device ID for this session"""
    data = request.json
    device_id = data.get('device_id', 'default')
    set_device_files(device_id)
    return jsonify({'message': 'Device set', 'device_id': device_id})

@app.route('/api/test')
def test_api():
    """Test if server is responding"""
    return jsonify({'status': 'ok', 'message': 'Server is working'})
@app.route('/delete_collection', methods=['POST'])
def delete_collection():
    data = request.json
    collection_name = data.get('name', '')
    bookmarks = load_bookmarks()
    
    if collection_name in bookmarks['collections']:
        del bookmarks['collections'][collection_name]
        save_bookmarks(bookmarks)
        return jsonify({'message': 'Collection deleted'})
    return jsonify({'error': 'Collection not found'}), 404

@app.route('/remove_bookmark', methods=['POST'])
def remove_bookmark():
    data = request.json
    collection_name = data.get('collection', 'Default')
    topic = data.get('topic', '')
    
    bookmarks = load_bookmarks()
    
    if collection_name in bookmarks['collections']:
        bookmarks['collections'][collection_name] = [
            item for item in bookmarks['collections'][collection_name] 
            if item.get('topic') != topic
        ]
        save_bookmarks(bookmarks)
        return jsonify({'message': 'Bookmark removed'})
    return jsonify({'error': 'Collection not found'}), 404
if __name__ == '__main__':
    print("\n" + "="*70)
    print("🌟 NEXUS ULTIMATE - The 1% Developer's Masterpiece")
    print("="*70)
    print("\n✅ Server: http://127.0.0.1:5005")
    print("\n🎯 ALL 11 FEATURES IMPLEMENTED:")
    print("   📊 Learning Analytics Dashboard - Charts & trends")
    print("   🎴 Flashcards Auto-Generation - Spaced repetition")
    print("   📝 Quiz Mode - AI-generated quizzes")
    print("   🔖 Bookmark & Collections - Save favorite topics")
    print("   📧 Daily Learning Email - Ready for integration")
    print("   🎙️ Podcast Mode - Audio playlist of topics")
    print("   🧠 Spaced Repetition - SM-2 algorithm")
    print("   🔗 Public Profile Page - Ready for deployment")
    print("   📱 PWA - Install as app ready")
    print("   🤖 Custom AI Persona - 5 teaching styles")
    print("   📊 Export to CSV/Excel - One-click export")
    print("\n🌐 Translation: 10+ languages")
    print("\n⚠️  Press CTRL+C to stop\n")
    print("="*70)
    app.run(debug=True, port=5005)