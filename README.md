# Nexus AI Learning Platform

An AI-powered learning platform that helps users understand complex topics through personalized explanations, flashcards, quizzes, multilingual translation, and learning analytics.

---

# Project Overview

Nexus AI Learning is a full-stack educational platform designed to make learning more interactive and personalized using Large Language Models (LLMs).

The platform allows users to explore any topic, receive AI-generated explanations tailored to different teaching styles, create flashcards, generate quizzes, translate learning materials into multiple languages, and monitor their learning progress through analytics.

The application was developed using Python and Flask, with AI capabilities powered through OpenRouter and modern language models.

---

# Key Features

## AI Learning Assistant

* Generate explanations for any topic
* Multiple teaching personas
* Adjustable explanation difficulty levels
* AI-powered educational content generation

## Flashcards

* Create AI-generated flashcards
* Spaced repetition learning
* Review scheduling
* Flashcard collections

## Quiz Generator

* AI-generated quizzes
* Multiple question types
* Score tracking
* Quiz history

## Translation

* Translate educational content into 10+ languages
* Cached translations for improved performance

## Learning Analytics

* Learning progress dashboard
* Learning streak tracking
* Performance visualization
* Interactive charts

## User Experience

* Dark and Light themes
* Voice input support
* Bookmarks
* Collections
* Export learning data
* Responsive design

---

# Technology Stack

## Backend

* Python 3
* Flask
* OpenAI Python Library
* OpenRouter API
* python-dotenv

## Frontend

* HTML5
* CSS3
* JavaScript
* Chart.js
* Marked.js
* Font Awesome

## Deployment

* PythonAnywhere
* GitHub

---

# AI Models

The application supports multiple Large Language Models through OpenRouter.

Examples include:

* Google Gemini
* Mistral
* Llama

This allows users to choose between free and premium AI models depending on their requirements.

---

# System Workflow

1. User enters a learning topic.
2. The request is sent to the Flask backend.
3. The backend communicates with the selected AI model.
4. The AI generates a personalized explanation.
5. Users can create flashcards, quizzes, translations, and bookmarks.
6. Learning statistics are updated automatically.

---

# Application Features

* Personalized AI explanations
* Five teaching personas
* Three learning difficulty levels
* Flashcard generation
* Spaced repetition algorithm
* Quiz generation
* Learning analytics dashboard
* Translation support
* Bookmarks
* Collections
* Export to JSON/CSV
* Voice input
* Responsive interface

---

# Project Structure

```text
nexus-ai-learning/
│
├── web_app.py
├── requirements.txt
├── README.md
├── .env
├── render.yaml
└── static/
```

---

# Installation

```bash
git clone https://github.com/Hasaranga2005/nexus-ai-learning.git

cd nexus-ai-learning

pip install -r requirements.txt

python web_app.py
```

# Future Improvements

* User accounts and cloud synchronization
* PDF learning resources
* AI tutor conversations
* Collaborative study groups
* Mobile application
* OCR support for textbooks
* Speech synthesis

---

# Author

**Hasaranga Weerasinghe**

First-Class Honours Computing Graduate

Software Developer | AI & Digital Solutions

GitHub:
https://github.com/Hasaranga2005

LinkedIn:
https://linkedin.com/in/hasaranga-weerasinghe

Portfolio:
https://hasaranga2005.github.io/My-Portfolio/
