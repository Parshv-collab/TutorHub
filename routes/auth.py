from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required, current_user
from bson import ObjectId
from models import get_db
from models.user import User

auth_bp = Blueprint("auth", __name__)

def ensure_hardcoded_admin_exists():
    import os
    admin_email = os.environ.get("ADMIN_EMAIL", "admin@tutorhub.com").lower().strip()
    admin_user = User.get_by_email(admin_email)
    if not admin_user:
        admin_username = os.environ.get("ADMIN_USERNAME", "admin").lower().strip()
        admin_password = os.environ.get("ADMIN_PASSWORD", "AdminPass123!")
        user = User.create_user(
            username=admin_username,
            email=admin_email,
            password=admin_password,
            role="admin",
            name="Platform Admin",
            phone="0000000000"
        )
        # Explicitly create and verify a Teacher record for the admin
        from models.teacher import Teacher
        from bson import ObjectId
        teacher_model = Teacher.create_teacher(
            user_id=ObjectId(user.id),
            subjects=["Math", "Science"],
            bio="Master Administrator and Certified Instructor",
            hourly_rate=15,
            qualification="Master Administrator & Scholar"
        )
        teacher_model.verify(True)
        # Populate initial availability so mock testing classes are bookable
        db = get_db()
        db.teachers.update_one(
            {"_id": ObjectId(teacher_model.id)},
            {"$set": {
                "availability": {
                    "monday": ["00:00-23:59"],
                    "tuesday": ["00:00-23:59"],
                    "wednesday": ["00:00-23:59"],
                    "thursday": ["00:00-23:59"],
                    "friday": ["00:00-23:59"],
                    "saturday": ["00:00-23:59"],
                    "sunday": ["00:00-23:59"]
                }
            }}
        )

@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    ensure_hardcoded_admin_exists()
    if current_user.is_authenticated:
        return redirect(url_for("auth.dashboard_redirect"))

    from services.currency import COUNTRY_DATA, CURRENCY_DATA, detect_country_currency_by_ip
    from services.language import SUPPORTED_LANGUAGES, get_browser_language

    # Auto detect
    user_ip = request.headers.get("X-Forwarded-For", request.remote_addr) or ""
    if "," in user_ip:
        user_ip = user_ip.split(",")[0].strip()
    detected_country, detected_currency = detect_country_currency_by_ip(user_ip)
    detected_language = get_browser_language(request)

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "student").lower().strip()
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        board = request.form.get("board", "Other").strip()
        qualification = request.form.get("qualification", "Certified Tutor").strip() or "Certified Tutor"

        country = request.form.get("country", detected_country).strip()
        currency = request.form.get("currency", detected_currency).strip()
        language = request.form.get("language", detected_language).strip()

        # Validations
        if not username or not email or not password or not name:
            flash("All fields are required.", "danger")
            return render_template("auth/register.html",
                                   COUNTRY_DATA=COUNTRY_DATA,
                                   CURRENCY_DATA=CURRENCY_DATA,
                                   SUPPORTED_LANGUAGES=SUPPORTED_LANGUAGES,
                                   detected_country=detected_country,
                                   detected_currency=detected_currency,
                                   detected_language=detected_language)

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template("auth/register.html",
                                   COUNTRY_DATA=COUNTRY_DATA,
                                   CURRENCY_DATA=CURRENCY_DATA,
                                   SUPPORTED_LANGUAGES=SUPPORTED_LANGUAGES,
                                   detected_country=detected_country,
                                   detected_currency=detected_currency,
                                   detected_language=detected_language)

        if role == "admin":
            flash("Direct administrator registration is prohibited.", "danger")
            return render_template("auth/register.html",
                                   COUNTRY_DATA=COUNTRY_DATA,
                                   CURRENCY_DATA=CURRENCY_DATA,
                                   SUPPORTED_LANGUAGES=SUPPORTED_LANGUAGES,
                                   detected_country=detected_country,
                                   detected_currency=detected_currency,
                                   detected_language=detected_language)

        if role not in ["student", "teacher", "admin", "ngo_partner"]:
            flash("Invalid role selection.", "danger")
            return render_template("auth/register.html",
                                   COUNTRY_DATA=COUNTRY_DATA,
                                   CURRENCY_DATA=CURRENCY_DATA,
                                   SUPPORTED_LANGUAGES=SUPPORTED_LANGUAGES,
                                   detected_country=detected_country,
                                   detected_currency=detected_currency,
                                   detected_language=detected_language)

        # Check existing user
        if User.get_by_email(email):
            flash("Email already exists.", "danger")
            return render_template("auth/register.html",
                                   COUNTRY_DATA=COUNTRY_DATA,
                                   CURRENCY_DATA=CURRENCY_DATA,
                                   SUPPORTED_LANGUAGES=SUPPORTED_LANGUAGES,
                                   detected_country=detected_country,
                                   detected_currency=detected_currency,
                                   detected_language=detected_language)

        if User.get_by_username(username):
            flash("Username already taken.", "danger")
            return render_template("auth/register.html",
                                   COUNTRY_DATA=COUNTRY_DATA,
                                   CURRENCY_DATA=CURRENCY_DATA,
                                   SUPPORTED_LANGUAGES=SUPPORTED_LANGUAGES,
                                   detected_country=detected_country,
                                   detected_currency=detected_currency,
                                   detected_language=detected_language)

        # Create user
        try:
            user = User.create_user(username, email, password, role, name, phone, board, qualification, country, currency, language)
            flash("Registration successful. Please login.", "success")
            return redirect(url_for("auth.login"))
        except Exception as e:
            flash(f"Error creating user: {str(e)}", "danger")

    return render_template("auth/register.html",
                           COUNTRY_DATA=COUNTRY_DATA,
                           CURRENCY_DATA=CURRENCY_DATA,
                           SUPPORTED_LANGUAGES=SUPPORTED_LANGUAGES,
                           detected_country=detected_country,
                           detected_currency=detected_currency,
                           detected_language=detected_language)

@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    ensure_hardcoded_admin_exists()
    if current_user.is_authenticated:
        return redirect(url_for("auth.dashboard_redirect"))

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please enter email and password.", "danger")
            return render_template("auth/login.html")

        user = User.get_by_email(email)
        if not user:
            user = User.get_by_username(email) # Fallback to login with username

        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for("auth.dashboard_redirect"))
        else:
            flash("Invalid email/username or password.", "danger")

    return render_template("auth/login.html")

@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))

@auth_bp.route("/dashboard")
@login_required
def dashboard_redirect():
    ensure_hardcoded_admin_exists()
    if current_user.role == "student":
        return redirect(url_for("student.dashboard"))
    elif current_user.role == "teacher":
        return redirect(url_for("teacher.dashboard"))
    elif current_user.role == "admin":
        return redirect(url_for("admin.dashboard"))
    elif current_user.role == "ngo_partner":
        return redirect(url_for("ngo.dashboard"))
    return redirect(url_for("auth.login"))

@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        board = request.form.get("board", "Other").strip() if current_user.role == "student" else None

        if not name:
            flash("Name is required.", "danger")
            return render_template("auth/profile.html", current_user=current_user)

        current_user.update_profile(name, phone, board)
        flash("Profile updated successfully!", "success")
        return redirect(url_for("auth.profile"))

    return render_template("auth/profile.html", current_user=current_user)

@auth_bp.route("/change-password", methods=["POST"])
@login_required
def change_password():
    if current_user.role == 'admin':
        flash("Administrators are prohibited from changing passwords through this form.", "danger")
        return redirect(url_for("auth.profile"))

    old_password = request.form.get("old_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not old_password or not new_password or not confirm_password:
        flash("All fields are required.", "danger")
        return redirect(url_for("auth.profile"))

    if not current_user.check_password(old_password):
        flash("Incorrect current password.", "danger")
        return redirect(url_for("auth.profile"))

    if new_password != confirm_password:
        flash("New passwords do not match.", "danger")
        return redirect(url_for("auth.profile"))

    if len(new_password) < 6:
        flash("New password must be at least 6 characters long.", "danger")
        return redirect(url_for("auth.profile"))

    # Update password hash
    import bcrypt
    from models import get_db
    from bson import ObjectId
    db = get_db()
    password_hash = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    db.users.update_one({"_id": ObjectId(current_user.id)}, {"$set": {"password_hash": password_hash}})

    flash("Your password has been successfully updated.", "success")
    return redirect(url_for("auth.profile"))

@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    from models import get_db
    if current_user.is_authenticated:
        return redirect(url_for("auth.dashboard_redirect"))

    if request.method == "POST":
        identifier = request.form.get("email", "").lower().strip()
        if not identifier:
            flash("Please enter your registered username or email address.", "danger")
            return render_template("auth/forgot_password.html")

        user = User.get_by_email(identifier)
        if not user:
            user = User.get_by_username(identifier)

        if not user:
            flash("No account registered with this username or email address.", "danger")
            return render_template("auth/forgot_password.html")

        email = user.email

        # Generate 6-digit OTP
        import random
        otp_code = str(random.randint(100000, 999999))

        # Save to otps collection
        import datetime
        db = get_db()
        now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        expires_at = now + datetime.timedelta(minutes=10)

        # Upsert OTP for this email
        db.otps.update_one(
            {"email": email},
            {"$set": {
                "otp": otp_code,
                "created_at": now,
                "expires_at": expires_at
            }},
            upsert=True
        )

        # Send OTP
        from utils.email_utils import send_otp_email
        send_otp_email(email, otp_code)

        flash("A secure 6-digit One-Time Password (OTP) has been sent to your email. It will expire in 10 minutes.", "success")
        return redirect(url_for("auth.reset_password", email=email))

    return render_template("auth/forgot_password.html")

@auth_bp.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    if current_user.is_authenticated:
        return redirect(url_for("auth.dashboard_redirect"))

    email_param = request.args.get("email", "").strip()

    if request.method == "POST":
        email = request.form.get("email", "").lower().strip()
        otp_entered = request.form.get("otp", "").strip()
        new_password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not email or not otp_entered or not new_password:
            flash("All fields are required.", "danger")
            return render_template("auth/reset_password.html", email_param=email)

        if new_password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("auth/reset_password.html", email_param=email)

        if len(new_password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template("auth/reset_password.html", email_param=email)

        # Verify OTP
        import datetime
        from models import get_db
        import bcrypt
        db = get_db()

        otp_record = db.otps.find_one({"email": email})
        if not otp_record or otp_record.get("otp") != otp_entered:
            flash("Invalid OTP code or email address.", "danger")
            return render_template("auth/reset_password.html", email_param=email)

        # Check expiry
        now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        expires_at = otp_record["expires_at"]
        if hasattr(expires_at, "tzinfo") and expires_at.tzinfo is not None:
            expires_at = expires_at.replace(tzinfo=None)

        if now > expires_at:
            flash("This OTP code has expired. Please request a new one.", "danger")
            return redirect(url_for("auth.forgot_password"))

        # Update user password hash
        password_hash = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        db.users.update_one({"email": email}, {"$set": {"password_hash": password_hash}})

        # Securely delete used OTP record
        db.otps.delete_one({"email": email})

        flash("Your password has been successfully reset. Please login with your new credentials.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_password.html", email_param=email_param)
