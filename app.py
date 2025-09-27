from flask import Flask, request, session, jsonify,render_template,redirect,url_for,Response,flash
import os
import mysql.connector
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import random, string
import csv
from io import StringIO
import requests
from flask_mail import Mail, Message
import secrets
import datetime
from threading import Thread
from functools import wraps
from dotenv import load_dotenv

load_dotenv() 



app = Flask(__name__)
# Flask secret key
app.secret_key = os.getenv("SECRET_KEY")

# -------------------- FLASK-MAIL CONFIG --------------------
app.config['MAIL_SERVER'] = os.getenv("MAIL_SERVER")
app.config['MAIL_PORT'] = int(os.getenv("MAIL_PORT"))
app.config['MAIL_USE_TLS'] = os.getenv("MAIL_USE_TLS") == "True"
app.config['MAIL_USERNAME'] = os.getenv("MAIL_USERNAME")
app.config['MAIL_PASSWORD'] = os.getenv("MAIL_PASSWORD")
app.config['MAIL_DEFAULT_SENDER'] = os.getenv("MAIL_DEFAULT_SENDER")

mail = Mail(app)

# reCAPTCHA secret key
RECAPTCHA_SECRET_KEY = os.getenv("RECAPTCHA_SECRET_KEY")


# File upload config
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif'}

# Pagination
per_page = 6

# Genres
genres = ["Drama", "Comedy", "Fantasy", "Mystery", "Horror", "Children's"]

# ------------------- Helper Functions -------------------
def allowed_file(filename):
    return "." in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def author_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'author':
            return jsonify({"error": "Unauthorized"}), 403
        return f(*args, **kwargs)
    return wrapped

def user_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'user':
            return redirect(url_for('author_dashboard_page'))
        return f(*args, **kwargs)
    return wrapped

def login_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return wrapped

def get_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME")
    )


# ------------------- PUBLIC ROUTES -------------------
# ____________ FOR HOME __________________
@app.route("/featured_stories")
def featured_stories():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM stories limit 4")
    stories = cursor.fetchall()
    cursor.close()
    conn.close()
    return jsonify({"stories": stories})

# =================== PUBLIC STORIES FETCH ===============================
@app.route("/public_stories")
def public_stories():
    page = request.args.get('page', 1, type=int)
    offset = (page - 1) * per_page

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)   
    cursor.execute("SELECT * FROM stories ORDER BY title ASC LIMIT %s OFFSET %s", (per_page, offset))
    stories = cursor.fetchall()
    for story in stories:
        if story.get("story"):
            # Take the first two lines and join them with a space
            lines = story["story"].strip().split("\n")[:2]
            first_two_lines = " ".join(line.strip() for line in lines)[:100]  # optional: limit total chars
            story["first_line"] = first_two_lines
        else:
            story["first_line"] = ""

    cursor.execute("SELECT COUNT(*) AS total FROM stories")
    total = cursor.fetchone()['total']
    conn.close()

    total_pages = (total + per_page - 1) // per_page
    return jsonify({"stories": stories, "page": page, "total_pages": total_pages})

@app.route('/')
def home():
    return render_template('home.html')

@app.route('/public_all_stories_page')
def public_all_stories_page():
    # Public page for all stories (guests and logged-in users can access)
    return render_template('public_all_stories.html')

# =========== PUBLIC STORY SEARCH ====================
@app.route('/search_stories')
def search_stories():
    query = request.args.get('q', '').strip()
    if not query:
        return jsonify({'stories': []})

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)  
    search_term = f"%{query}%"
    cursor.execute("SELECT * FROM stories WHERE title LIKE %s", (search_term,))
    results = cursor.fetchall()
    cursor.close()
    conn.close()

    stories_list = []
    for s in results:
        stories_list.append({
            'story_id': s['story_id'],
            'title': s['title'],
            'author': s['author'],
            'genre': s['genre'],
            'first_line': s.get('first_line', ''),
            'content': s.get('story', ''),
            'filename': s['filename']
        })

    return jsonify({'stories': stories_list})

# ===================== PUBLIC STORIES END ===========================

# --- Public Story Page ---
@app.route("/public_story/<int:story_id>")
def public_story(story_id):
    return render_template("public_view_story.html", story_id=story_id)

# --------------- PUBLIC STORY FETCH --------------------
@app.route("/get_story/<int:story_id>")
def get_story(story_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM stories WHERE story_id = %s", (story_id,))
    story = cursor.fetchone()
    conn.close()
    if not story:
        return jsonify({"error": "Story not found"}), 404
    return jsonify(story)

# ------------------- AUTHENTICATION -------------------
def send_async_email(app, msg):
    with app.app_context():
        try:
            mail.send(msg)
        except Exception as e:
            print("Email sending failed:", str(e))

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'GET':
        return render_template("signup.html")

    # Get form data
    username = request.form.get('username')
    email = request.form.get('email')
    password = request.form.get('password')
    gender = request.form.get('gender')
    genre = request.form.get('genre')
    experience_level = request.form.get("experience_level")
    bio = request.form.get('bio')
    role = request.form.get('role', 'user')  # default 'user'
    dob = request.form.get('dob')
    country = request.form.get('country')
    state = request.form.get('state')
    city = request.form.get('city')
    profile_pic = request.files.get('profile_pic')

    if not all([username, password, email, gender, genre,experience_level, bio, dob, role, country, state, city]):
        return jsonify({"error": "All fields are required"}), 400

    # Handle profile picture
    profile_pic_name = None
    if profile_pic and allowed_file(profile_pic.filename):
        filename = secure_filename(profile_pic.filename)
        uploads_dir = os.path.join(app.root_path, 'static/uploads')
        os.makedirs(uploads_dir, exist_ok=True)
        filepath = os.path.join(uploads_dir, filename)
        profile_pic.save(filepath)
        profile_pic_name = filename

    # Hash password
    hashed_password = generate_password_hash(password)

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Check duplicate username or email
    cursor.execute("SELECT * FROM users WHERE username=%s OR email=%s", (username, email))
    user = cursor.fetchone()
    if user:
        conn.close()
        return jsonify({"error": "Username or Email already exists"}), 400

    # Insert user into DB
    cursor.execute(
        "INSERT INTO users (username, email, password, profile_pic, gender, genre,experience_level, bio, dob, role, country, state, city) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,%s,%s)",
        (username, email, hashed_password, profile_pic_name, gender, genre,experience_level, bio, dob, role, country, state, city)
    )
    conn.commit()
    conn.close()

    # ✅ Send Emails (async → non-blocking)
    welcome_msg = Message(
        subject="Welcome to StoryHour 🎉",
        recipients=[email],
        body=f"Hi {username},\n\nWelcome to StoryHour! Your journey of storytelling starts here.\n\nHappy Writing!\nStoryHour Team"
    )
    admin_msg = Message(
        subject="New User Signup - StoryHour",
        recipients=["storynotification9@gmail.com"],  # 🔹 replace with your admin email
        body=f"A new user just signed up!\n\nUsername: {username}\nEmail: {email}\nGender: {gender}\nLocation: {city}, {state}, {country}"
    )

    Thread(target=send_async_email, args=(app, welcome_msg)).start()
    Thread(target=send_async_email, args=(app, admin_msg)).start()

    return jsonify({"success": "Account created successfully! Check your email."})

@app.route('/generate_captcha')
def generate_captcha():    
    captcha_text = ''.join(random.choices(string.ascii_uppercase + string.digits, k=5))
    session['captcha'] = captcha_text  # Store in session
    return jsonify({"captcha": captcha_text})

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'GET':
        return render_template("login.html")

    username = request.form.get('username')
    password = request.form.get('password')
    captcha_input = request.form.get('captcha')

    if not username or not password or not captcha_input:
        return jsonify({"error": "All fields are required"}), 400

    # Verify CAPTCHA
    if captcha_input.upper() != session.get('captcha', '').upper():
        return jsonify({"error": "Invalid CAPTCHA"}), 400

    # Verify user credentials
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE username=%s", (username,))
    user = cursor.fetchone()

    if user and check_password_hash(user['password'], password):
        # Check first login
        first_login = user.get('is_first_login', True)

        # If first login, update DB
        if first_login:
            cursor.execute("UPDATE users SET is_first_login=FALSE WHERE user_id=%s", (user['user_id'],))
            conn.commit()

        session['logged_in'] = True
        session['username'] = user['username']
        session['user_id'] = user['user_id']
        session['role'] = user['role']

        conn.close()
        
        # Determine redirect URL based on role
        if user['role'] == 'author':
            redirect_url = url_for('author_dashboard_page')
        else:
            redirect_url = url_for('user_dashboard_page')
            
        return jsonify({
            "success": "Login successful",
            "user_id": user['user_id'],
            "username": user['username'],
            "role": user['role'],
            "first_login": first_login,
            "redirect_url": redirect_url
        })

    conn.close()
    return jsonify({"error": "Invalid username or password"}), 400

# ============================== FORGOT PASSWORD AND RESET PASSWORD ========================
@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():    
    if request.method == 'GET':
        return render_template("forgot_password.html")

    email = request.form.get('email')
    if not email:
        return jsonify({"error": "Email is required"}), 400

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE email=%s", (email,))
    user = cursor.fetchone()

    if not user:
        conn.close()
        return jsonify({"error": "Email not found"}), 404

    # Generate reset token
    token = secrets.token_urlsafe(32)
    expiry = datetime.datetime.utcnow() + datetime.timedelta(hours=1)  # valid for 1 hour

    cursor.execute("UPDATE users SET reset_token=%s, reset_expiry=%s WHERE email=%s",
                   (token, expiry, email))
    conn.commit()
    conn.close()

    # Send reset email
    reset_link = url_for('reset_password', token=token, _external=True)
    msg = Message(
        subject="Password Reset Request",
        recipients=[email],
        body=f"Hi {user['username']},\n\nClick the link below to reset your password:\n{reset_link}\n\nThis link is valid for 1 hour.\n\nIf you didn't request this, ignore this email."
    )
    Thread(target=send_async_email, args=(app, msg)).start()

    return render_template("forgot_password.html", success="Password reset link has been sent to your email.")

@app.route('/reset_password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    if request.method == 'GET':
        return render_template("reset_password.html", token=token)

    new_password = request.form.get('password')
    confirm_password = request.form.get('confirm_password')

    # Check empty fields
    if not new_password or not confirm_password:
        return render_template("reset_password.html", token=token, error="Both password fields are required.")

    # Check mismatch
    if new_password != confirm_password:
        return render_template("reset_password.html", token=token, error="Passwords do not match.")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE reset_token=%s", (token,))
    user = cursor.fetchone()

    if not user:
        conn.close()
        return render_template("reset_password.html", token=token, error="Invalid or expired token.")

    # Check expiry
    if user['reset_expiry'] < datetime.datetime.utcnow():
        conn.close()
        return render_template("reset_password.html", token=token, error="Token expired.")

    # Update password
    hashed_password = generate_password_hash(new_password)
    cursor.execute("UPDATE users SET password=%s, reset_token=NULL, reset_expiry=NULL WHERE user_id=%s",
                   (hashed_password, user['user_id']))
    conn.commit()
    conn.close()

    return render_template("reset_success.html", success="Your password has been reset successfully!")

# ===== User Profile =====
@app.route('/profile')
@login_required
def profile():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE user_id=%s", (session['user_id'],))
    user = cursor.fetchone()
    conn.close()

    if user:
        country_name = state_name = city_full = ""

        # Optional: If you want full names using API
        API_KEY = os.getenv("COUNTRYSTATECITY_API_KEY")
        HEADERS = {"X-CSCAPI-KEY": API_KEY}


        if user.get('country'):
            res = requests.get(f"https://api.countrystatecity.in/v1/countries/{user['country']}", headers=HEADERS)
            if res.ok:
                country_name = res.json().get("name", user['country'])

        if user.get('state'):
            res = requests.get(f"https://api.countrystatecity.in/v1/countries/{user['country']}/states/{user['state']}", headers=HEADERS)
            if res.ok:
                state_name = res.json().get("name", user['state'])

        if user.get('city'):
            city_full = user['city']

        user['location'] = ", ".join(filter(None, [city_full,state_name,country_name ]))

        # Profile picture
        if user.get('profile_pic'):
            user['profile_pic_url'] = url_for('static', filename=f"uploads/{user['profile_pic']}")
        else:
            user['profile_pic_url'] = url_for('static', filename='default_avatar.png')

    return render_template("profile.html", user=user)

@app.route("/edit_account_page")
@login_required
def edit_account_page():   
    return render_template("edit_account.html")

@app.route("/edit_account", methods=["GET", "POST"])
@login_required
def edit_account():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "GET":
        cursor.execute(
            "SELECT username, email, gender, genre,experience_level, bio, dob, country, state, city, profile_pic "
            "FROM users WHERE user_id=%s",
            (session['user_id'],)
        )
        user = cursor.fetchone()
        conn.close()

        if not user:
            return jsonify({"error": "User not found"}), 404

        if user.get('dob'):
            user['dob'] = user['dob'].strftime("%Y-%m-%d")
        return jsonify(user)

    # POST method
    username = request.form.get("username")
    email = request.form.get("email")
    gender = request.form.get("gender")
    genre = request.form.get("genre")
    bio = request.form.get("bio")
    dob = request.form.get("dob")
    country = request.form.get("country")
    state = request.form.get("state")
    city = request.form.get("city")
    profile_pic = request.files.get("profile_pic")

    if not all([username, email, gender, genre, bio, dob, country, state, city]):
        conn.close()
        return jsonify({"error": "All fields are required"}), 400

    profile_pic_name = None
    if profile_pic and allowed_file(profile_pic.filename):
        filename = secure_filename(profile_pic.filename)
        uploads_dir = os.path.join(app.root_path, 'static/uploads')
        os.makedirs(uploads_dir, exist_ok=True)
        filepath = os.path.join(uploads_dir, filename)
        profile_pic.save(filepath)
        profile_pic_name = filename

    try:
        if profile_pic_name:
            cursor.execute(
                "UPDATE users SET username=%s, email=%s, gender=%s, genre=%s, bio=%s, dob=%s, "
                "country=%s, state=%s, city=%s, profile_pic=%s WHERE user_id=%s",
                (username, email, gender, genre, bio, dob, country, state, city, profile_pic_name, session['user_id'])
            )
        else:
            cursor.execute(
                "UPDATE users SET username=%s, email=%s, gender=%s, genre=%s, bio=%s, dob=%s, "
                "country=%s, state=%s, city=%s WHERE user_id=%s",
                (username, email, gender, genre, bio, dob, country, state, city, session['user_id'])
            )

        conn.commit()
        session['username'] = username
        return jsonify({"success": "Account updated successfully"})
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

@app.route("/change_password_page")
@login_required
def change_password_page():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT username FROM users WHERE user_id=%s", (session['user_id'],))
    user = cursor.fetchone()
    cursor.close()
    conn.close()

    if not user:
        return redirect(url_for('login'))
    
    return render_template("change_password.html", username=user['username'])

@app.route("/change_password", methods=["POST"])
@login_required
def change_password():
    old_password = request.form.get("old_password")
    new_password = request.form.get("new_password")
    confirm_password = request.form.get("confirm_password")

    if not old_password or not new_password or not confirm_password:
        return jsonify({"error": "All password fields required"}), 400
    if new_password != confirm_password:
        return jsonify({"error": "New and confirm passwords do not match"}), 400

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT password FROM users WHERE user_id=%s", (session['user_id'],))
    user = cursor.fetchone()

    if not user or not check_password_hash(user['password'], old_password):
        conn.close()
        return jsonify({"error": "Old password is incorrect"}), 400

    new_hashed = generate_password_hash(new_password)
    cursor.execute("UPDATE users SET password=%s WHERE user_id=%s", (new_hashed, session['user_id']))
    conn.commit()
    conn.close()

    return jsonify({"message": "Password updated successfully"})

@app.route('/delete_account', methods=['POST'])
@login_required
def delete_account():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM users WHERE user_id=%s", (session['user_id'],))
    conn.commit()
    conn.close()

    session.clear()
    return jsonify({"success": "Account deleted successfully"})

@app.route('/logout')
def logout():
    role = session.get('role')
    session.clear()
    
    # Redirect based on previous role
    if role == 'author':
        return redirect(url_for('home'))
    else:
        return redirect(url_for('home'))

# ------------------- ROLE-BASED DASHBOARDS -------------------

def check_if_user_has_stories(user_id):
    conn = get_connection()  
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM stories WHERE user_id = %s", (user_id,))
    count = cursor.fetchone()[0]
    conn.close()
    return count > 0

# ========== AUTHOR DASHBOARD ==========
# ========== AUTHOR DASHBOARD ==========
@app.route("/author_dashboard")
@author_required
def author_dashboard_page():
    user_id = session['user_id']
    role = session.get('role')

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Fetch user info (single query)
    cursor.execute("SELECT is_first_login, country, state, city FROM users WHERE user_id=%s", (user_id,))
    user = cursor.fetchone()

    if not user:
        cursor.close()
        conn.close()
        return render_template("author_dashboard.html", first_login=False, role=role, has_stories=False, city="")

    # Extract values
    first_login = bool(user.get('is_first_login', False))
    country = user.get('country') or ""
    state = user.get('state') or ""
    city = user.get('city') or ""

    # Update session
    session['country'] = country
    session['state'] = state
    session['city'] = city

    # Check if user has stories
    has_stories = check_if_user_has_stories(user_id)

    # Update DB first_login if user has created a story
    if first_login and has_stories:
        cursor.execute("UPDATE users SET is_first_login=FALSE WHERE user_id=%s", (user_id,))
        conn.commit()
        first_login = False

    cursor.close()
    conn.close()

    # Pass city into template so both the card title and JS can use it
    return render_template(
        "author_dashboard.html",
        first_login=first_login,
        role=role,
        has_stories=has_stories,
        city=city
    )




@app.route("/author/author_dashboard")
@author_required
def author_dashboard():
    page = request.args.get('page', 1, type=int)
    search_query = request.args.get('search', '', type=str).strip()
    offset = (page - 1) * per_page

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Fetch stories
    if search_query:
        search_like = f"%{search_query}%"
        cursor.execute(
            "SELECT * FROM stories WHERE user_id=%s AND title LIKE %s ORDER BY title ASC LIMIT %s OFFSET %s",
            (session['user_id'], search_like, per_page, offset)
        )
    else:
        cursor.execute(
            "SELECT * FROM stories WHERE user_id=%s ORDER BY title ASC LIMIT %s OFFSET %s",
            (session['user_id'], per_page, offset)
        )
    stories = cursor.fetchall()

    # Total stories count
    if search_query:
        cursor.execute(
            "SELECT COUNT(*) AS total FROM stories WHERE user_id=%s AND title LIKE %s",
            (session['user_id'], search_like)
        )
    else:
        cursor.execute("SELECT COUNT(*) AS total FROM stories WHERE user_id=%s", (session['user_id'],))
    total = cursor.fetchone()['total']

    # Total likes across all stories
    cursor.execute("SELECT SUM(likes) AS total_likes FROM stories WHERE user_id=%s", (session['user_id'],))
    total_likes = cursor.fetchone()['total_likes'] or 0

    conn.close()
    total_pages = (total + per_page - 1) // per_page

    return jsonify({
        "stories": stories,
        "page": page,
        "total_pages": total_pages,
        "total_likes": total_likes,
        "first_login": False
    })

# ========== USER DASHBOARD ==========

@app.route("/like_story/<int:story_id>", methods=["POST"])
def like_story(story_id):
    if 'user_id' not in session:
        return jsonify({"error": "Not logged in"}), 401

    user_id = session['user_id']
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Check if user already liked
    cursor.execute("SELECT * FROM story_likes WHERE story_id=%s AND user_id=%s", (story_id, user_id))
    liked = cursor.fetchone()

    if liked:
        # Remove like
        cursor.execute("DELETE FROM story_likes WHERE story_id=%s AND user_id=%s", (story_id, user_id))
        cursor.execute("UPDATE stories SET likes = likes - 1 WHERE story_id=%s", (story_id,))
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"liked": False, "likes": get_story_likes_count(story_id)})
    else:
        # Add like
        cursor.execute("INSERT INTO story_likes (story_id, user_id) VALUES (%s, %s)", (story_id, user_id))
        cursor.execute("UPDATE stories SET likes = likes + 1 WHERE story_id=%s", (story_id,))
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"liked": True, "likes": get_story_likes_count(story_id)})

def get_story_likes_count(story_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT likes FROM stories WHERE story_id=%s", (story_id,))
    result = cursor.fetchone()
    cursor.close()
    conn.close()
    return result[0] if result else 0

def check_if_user_liked(story_id, user_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM story_likes WHERE story_id=%s AND user_id=%s", (story_id, user_id))
    liked = cursor.fetchone() is not None
    cursor.close()
    conn.close()
    return liked


# ---------------- Comments ----------------
@app.route("/comment_story/<int:story_id>", methods=["POST"])
@user_required
def comment_story(story_id):
    comment_text = request.form.get('comment', '').strip()
    if not comment_text:
        return jsonify({"error": "Comment cannot be empty"}), 400

    user_id = session['user_id']
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO story_comments (story_id, user_id, comment) VALUES (%s, %s, %s)",
                   (story_id, user_id, comment_text))
    conn.commit()
    cursor.close()
    conn.close()
    return jsonify({"success": True, "comment": comment_text})

@app.route("/get_comments/<int:story_id>")
@user_required
def get_comments(story_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT c.comment_id, c.comment, c.created_at, u.username 
        FROM story_comments c 
        JOIN users u ON c.user_id=u.user_id 
        WHERE c.story_id=%s ORDER BY c.created_at DESC
    """, (story_id,))
    comments = cursor.fetchall()
    cursor.close()
    conn.close()
    return jsonify({"comments": comments})

@app.route("/user_dashboard")
@user_required
def user_dashboard_page():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('login'))

    # Fetch user from database
    conn = get_connection()  # Your DB connection function
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE user_id=%s", (user_id,))
    user = cursor.fetchone()
    cursor.close()
    conn.close()

    if user:
        session['country'] = user['country']
        session['state'] = user['state']
        session['city'] = user['city']

    return render_template("user_dashboard.html", role=session.get('role'))

@app.route("/user/user_dashboard")
@user_required
def user_dashboard():
    # For regular users, return all public stories
    page = request.args.get('page', 1, type=int)
    offset = (page - 1) * per_page

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM stories ORDER BY created_at DESC LIMIT %s OFFSET %s", (per_page, offset))
    stories = cursor.fetchall()
    
    # Add first_line for preview
    for story in stories:
        if story.get("story"):
            lines = story["story"].strip().split("\n")[:2]
            first_two_lines = " ".join(line.strip() for line in lines)[:100]
            story["first_line"] = first_two_lines
        else:
            story["first_line"] = ""

    cursor.execute("SELECT COUNT(*) AS total FROM stories")
    total = cursor.fetchone()['total']
    conn.close()

    total_pages = (total + per_page - 1) // per_page
    return jsonify({"stories": stories, "page": page, "total_pages": total_pages})


# --- Public Story Page ---
@app.route("/user_story/<int:story_id>")
def user_story(story_id):
    return render_template("user_view_story.html", story_id=story_id)

# --------------- PUBLIC STORY FETCH --------------------
@app.route("/get_user_story/<int:story_id>")
def get_user_story(story_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM stories WHERE story_id = %s", (story_id,))
    story = cursor.fetchone()
    conn.close()
    if not story:
        return jsonify({"error": "Story not found"}), 404
    return jsonify(story)


# ------------------- STORY CRUD (AUTHORS ONLY) -------------------
@app.route('/add_story', methods=["GET","POST"])
@author_required
def add_story():
    if request.method == "POST":
        title = request.form.get("title")
        genre = request.form.get("genre")
        story = request.form.get("story")
        file = request.files.get('file')

        author = session['username']
        user_id = session['user_id']

        if not (title and author and genre and story and file):
            return jsonify({"error": "All fields are required"}), 400
        if not allowed_file(file.filename):
            return jsonify({"error": "Invalid file type"}), 400

        filename = secure_filename(file.filename)
        uploads_dir = os.path.join(app.root_path, 'static/uploads')
        os.makedirs(uploads_dir, exist_ok=True)
        file.save(os.path.join(uploads_dir, filename))

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO stories (title, author, genre, filename, story, user_id) VALUES (%s,%s,%s,%s,%s,%s)",
            (title, author, genre, filename, story, user_id)
        )
        conn.commit()
        conn.close()
        return jsonify({"success": "Story created successfully"})
    
    return render_template("add_story.html")

@app.route("/view_story/<int:story_id>")
@login_required
def view_story(story_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM stories WHERE story_id = %s", (story_id,))
    story = cursor.fetchone()
    conn.close()

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        if not story:
            return jsonify({"error": "Story not found"}), 404
        return jsonify(story)

    return render_template("view_story.html", story=story, story_id=story_id)

@app.route("/edit_story")
@author_required
def edit_story_page():
    story_id = request.args.get("story_id")
    if not story_id:
        return "No story_id provided", 400
    return render_template("edit_story.html", story_id=story_id)

@app.route("/edit_story_api", methods=["GET"])
@author_required
def edit_story_api():
    story_id = request.args.get("story_id")
    if not story_id:
        return jsonify({"error": "Story ID required"}), 400

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        "SELECT * FROM stories WHERE story_id=%s AND user_id=%s",
        (story_id, session['user_id'])
    )
    story = cursor.fetchone()
    conn.close()

    if not story:
        return jsonify({"error": "Story not found or unauthorized"}), 403

    return jsonify(story)

# ----------------- UPDATE STORY API -----------------
@app.route("/update_story", methods=["POST"])
@author_required
def update_story():
    if 'user_id' not in session:
        return jsonify({"error": "Not logged in"}), 401

    story_id = request.form.get("story_id")
    title = request.form.get("title")
    author = request.form.get("author")
    genre = request.form.get("genre")
    story_text = request.form.get("story")
    file = request.files.get("file")

    if not all([story_id, title, author, genre, story_text]):
        return jsonify({"error": "All fields except image are required"}), 400

    conn = get_connection()
    cursor = conn.cursor()

    # Handle optional image
    filename = None
    if file and file.filename != "":
        filename = file.filename
        file.save(f"./static/uploads/{filename}")

    if filename:
        cursor.execute("""
            UPDATE stories
            SET title=%s, author=%s, genre=%s, story=%s, filename=%s
            WHERE story_id=%s AND user_id=%s
        """, (title, author, genre, story_text, filename, story_id, session['user_id']))
    else:
        cursor.execute("""
            UPDATE stories
            SET title=%s, author=%s, genre=%s, story=%s
            WHERE story_id=%s AND user_id=%s
        """, (title, author, genre, story_text, story_id, session['user_id']))

    conn.commit()
    conn.close()

    return jsonify({"success": "Story updated successfully"})

@app.route("/delete_story", methods=["DELETE"])
@author_required
def delete_story():
    if 'user_id' not in session:
        return jsonify({"error": "Not logged in"}), 401

    story_id = request.args.get("story_id")  
    if not story_id:
        return jsonify({"error": "Story ID required"}), 400

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM stories WHERE story_id=%s AND user_id=%s",
        (story_id, session['user_id'])
    )
    conn.commit()
    conn.close()
    return jsonify({"message": "Story deleted successfully"})

# ------------------- SEARCH PAGE -------------------
@app.route("/search")
def search_page():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template("search_story.html")

# ------------------- SEARCH AJAX WITH PAGINATION -------------------
@app.route("/search_ajax", methods=["GET"])
def search_ajax():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    query = request.args.get("query", "").strip()
    page = int(request.args.get("page", 1))   
    per_page = 5                              
    offset = (page - 1) * per_page
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if query:        
        cursor.execute(
            """
            SELECT story_id, title, author, genre, story, filename
            FROM stories
            WHERE user_id = %s AND (title LIKE %s OR story LIKE %s)
            ORDER BY story_id DESC
            LIMIT %s OFFSET %s
            """,
            (session["user_id"], f"%{query}%", f"%{query}%", per_page, offset)
        )
        results = cursor.fetchall()
        
        cursor.execute(""" SELECT COUNT(*) as total FROM stories
                        WHERE user_id = %s AND (title LIKE %s OR story LIKE %s)""",(session["user_id"], f"%{query}%", f"%{query}%")
                       )
    else:        
        cursor.execute(
            """
            SELECT story_id, title, author, genre, story, filename
            FROM stories
            WHERE user_id = %s
            ORDER BY story_id DESC
            LIMIT %s OFFSET %s
            """,
            (session["user_id"], per_page, offset)
        )
        results = cursor.fetchall()

        cursor.execute("""SELECT COUNT(*) as total FROM stories WHERE user_id = %s""",(session["user_id"],))

    total = cursor.fetchone()["total"]
    cursor.close()

    total_pages = (total + per_page - 1) // per_page  # ceil division

    return jsonify({"results": results,"page": page,"total_pages": total_pages,"total": total})

# Search stories
@app.route('/search_story')
def search_story():
    query = request.args.get('q', '').strip()
    if not query:
        return jsonify({'stories': []})
    
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)  
    search_term = f"%{query}%"
    page = int(request.args.get('page', 1))
    per_page = 6
    offset = (page - 1) * per_page

    cursor.execute("""SELECT story_id, user_id, title, author, genre, filename, LEFT(story, 200) AS first_line
    FROM stories
    WHERE title LIKE %s OR author LIKE %s OR story LIKE %s
    ORDER BY story_id DESC
    LIMIT %s OFFSET %s""", (search_term, search_term, search_term, per_page, offset))

    results = cursor.fetchall()
    cursor.close()

    return jsonify({'stories': results})

# -----------------EXPORT CSV --------------------
@app.route("/export_csv")
def export_csv():
    if 'user_id' not in session:
        return "Unauthorized", 401

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT title, author, genre,story,created_at
        FROM stories
        WHERE user_id = %s
    """, (session['user_id'],))
    stories = cursor.fetchall()
    cursor.close()
    conn.close()

    # In-memory CSV
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["Title", "Author", "Genre","Story","Created at"]) 
    for s in stories:
        writer.writerow([s['title'], s['author'], s['genre'],s['story'],s['created_at']])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=stories.csv"}
    )




# ------------------- RUN APP -------------------
if __name__ == "__main__":
    app.run(debug=True)
