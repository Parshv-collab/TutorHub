from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required, current_user
from models.user import User

auth_bp = Blueprint("auth", __name__)

@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("auth.dashboard_redirect"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "student").lower().strip()
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        board = request.form.get("board", "Other").strip()

        # Validations
        if not username or not email or not password or not name:
            flash("All fields are required.", "danger")
            return render_template("auth/register.html")

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template("auth/register.html")

        if role not in ["student", "teacher", "admin", "ngo_partner"]:
            flash("Invalid role selection.", "danger")
            return render_template("auth/register.html")

        # Check existing user
        if User.get_by_email(email):
            flash("Email already exists.", "danger")
            return render_template("auth/register.html")

        if User.get_by_username(username):
            flash("Username already taken.", "danger")
            return render_template("auth/register.html")

        # Create user
        try:
            user = User.create_user(username, email, password, role, name, phone, board)
            flash("Registration successful. Please login.", "success")
            return redirect(url_for("auth.login"))
        except Exception as e:
            flash(f"Error creating user: {str(e)}", "danger")

    return render_template("auth/register.html")

@auth_bp.route("/login", methods=["GET", "POST"])
def login():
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
