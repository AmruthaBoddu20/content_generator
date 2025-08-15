import os
from flask import Flask, render_template, request, redirect, url_for, flash, session
from dotenv import load_dotenv
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from models import db, User, History
from google import generativeai as genai

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv("SECRET_KEY", "replace_with_secure_key")
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///site.db'
db.init_app(app)

login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

API_KEY = os.getenv("GEMINI_API_KEY")
genai.configure(api_key=API_KEY)
MODEL_NAME = "gemini-2.5-flash"
model = genai.GenerativeModel(MODEL_NAME)

TEMPLATE_LIST = [
    {"name": "Product Launch", "body": "Introducing [Product]. Key features: [Features]. Why it matters: [Reason]."},
    {"name": "How-to Guide", "body": "Step-by-step tutorial for [Task]. Steps: [Steps]. Tips: [Tips]."},
    {"name": "Tech News Update", "body": "Latest in [Domain]: [News]. Context: [Background]. Impact: [Significance]."},
    {"name": "Blog Post", "body": "Title: [Blog Title]. Introduction: [Intro]. Main Content: [Paragraphs]. Conclusion: [Summary or Call to Action]."},
    {"name": "Social Media Post", "body": "Platform: [Which Platform]. Message: [Main Content]. Hashtags: [Hashtags]. Call to Action: [CTA]."}
]

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", username=current_user.username)

@app.route("/generate", methods=["GET", "POST"])
@login_required
def generate_content():
    if request.method == "POST":
        session['keywords'] = request.form['keywords']
        session['style'] = request.form['style']
        session['tone'] = request.form['tone']
        session['user_description'] = request.form['user_description']
        return redirect(url_for('choose_template'))
    return render_template("generate.html")

@app.route("/choose_template", methods=["GET", "POST"])
@login_required
def choose_template():
    if request.method == "POST":
        session['selected_template'] = request.form['template_choice']
        return redirect(url_for('show_responses'))
    return render_template("choose_template.html", template_list=TEMPLATE_LIST)

@app.route("/show_responses")
@login_required
def show_responses():
    template_name = session.get('selected_template')
    keywords = session.get('keywords')
    style = session.get('style')
    tone = session.get('tone')
    user_description = session.get('user_description')
    template_body = next((t['body'] for t in TEMPLATE_LIST if t["name"] == template_name), "")
    n_responses = 3

    prompt = (
        f"Use the following template:\n{template_body}\n"
        f"Create original content based on: {keywords}.\n"
        f"Style: {style}, Tone: {tone}.\n"
        f"{user_description}\n"
        f"Provide a full draft with original details, removing placeholders."
    )

    responses = []
    for _ in range(n_responses):
        try:
            result = model.generate_content(prompt)
            responses.append(result.text)
        except Exception as e:
            responses.append(f"Error: {e}")

    history = History(prompt=prompt, result_text=responses[0], user_id=current_user.id)
    db.session.add(history)
    db.session.commit()

    return render_template("show_responses.html", template_name=template_name, responses=responses)


@app.route("/history")
@login_required
def history():
    histories = History.query.filter_by(user_id=current_user.id).order_by(History.timestamp.desc()).all()
    return render_template('history.html', histories=histories)


@app.route("/login", methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        pw = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, pw):
            login_user(user)
            return redirect(url_for('dashboard'))
        flash('Invalid username or password.')
    return render_template('login.html')


@app.route("/signup", methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        pw = request.form['password']
        if User.query.filter_by(username=username).first():
            flash('Username already exists, please choose another.')
            return render_template('signup.html')
        hashed_pw = generate_password_hash(pw)
        user = User(username=username, password=hashed_pw)
        db.session.add(user)
        db.session.commit()
        flash('Signup successful! Please log in.')
        return redirect(url_for('login'))
    return render_template('signup.html')


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)
