from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from bson import ObjectId
import datetime
from models import get_db
from models.user import User
from models.teacher import Teacher
from models.booking import Booking
from models.class_model import ClassModel
from models.transaction import Transaction

admin_bp = Blueprint("admin", __name__)

@admin_bp.route("/dashboard")
@login_required
def dashboard():
    if current_user.role != "admin":
        return redirect(url_for("auth.dashboard_redirect"))

    db = get_db()

    # Analytics
    # 1. Total revenue: sum of transaction amounts for 'points_purchase' with status 'success'
    revenue_cursor = db.transactions.aggregate([
        {"$match": {"type": "points_purchase", "status": "success"}},
        {"$group": {"_id": None, "total": {"$sum": "$amount"}}}
    ])
    revenue_list = list(revenue_cursor)
    total_revenue = revenue_list[0]["total"] if revenue_list else 0

    # 2. Total transactions
    total_transactions = db.transactions.count_documents({})

    # 3. Active bookings (status 'confirmed')
    active_bookings = db.bookings.count_documents({"status": "confirmed"})

    return render_template(
        "admin/dashboard.html",
        total_revenue=total_revenue,
        total_transactions=total_transactions,
        active_bookings=active_bookings
    )

@admin_bp.route("/users")
@login_required
def users():
    if current_user.role != "admin":
        return redirect(url_for("auth.dashboard_redirect"))

    db = get_db()
    users_cursor = db.users.find({}).sort("created_at", -1)
    users_list = []
    for u in users_cursor:
        u["id"] = str(u["_id"])
        users_list.append(u)

    return render_template("admin/users.html", users=users_list)

@admin_bp.route("/edit-user/<user_id>", methods=["GET", "POST"])
@login_required
def edit_user(user_id):
    if current_user.role != "admin":
        return redirect(url_for("auth.dashboard_redirect"))

    db = get_db()
    user_data = db.users.find_one({"_id": ObjectId(user_id)})
    if not user_data:
        flash("User not found.", "danger")
        return redirect(url_for("admin.users"))

    target_user = User(user_data)

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        email = request.form.get("email", "").strip().lower()
        points = int(request.form.get("points", 0))
        role = request.form.get("role", "student").strip()

        db.users.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": {
                "username": username,
                "email": email,
                "wallet.points": points,
                "role": role
            }}
        )
        flash("User details successfully updated by administrator.", "success")
        return redirect(url_for("admin.users"))

    return render_template("admin/edit_user.html", target_user=target_user)

@admin_bp.route("/transactions")
@login_required
def transactions():
    if current_user.role != "admin":
        return redirect(url_for("auth.dashboard_redirect"))

    db = get_db()
    tx_cursor = db.transactions.find({}).sort("created_at", -1)
    tx_list = []
    for tx in tx_cursor:
        tx["id"] = str(tx["_id"])
        # Add username if possible
        usr = User.get_by_id(tx["user_id"])
        tx["username"] = usr.username if usr else "Unknown"
        tx_list.append(tx)

    return render_template("admin/transactions.html", transactions=tx_list)

@admin_bp.route("/pending-teachers")
@login_required
def pending_teachers():
    if current_user.role != "admin":
        return redirect(url_for("auth.dashboard_redirect"))

    db = get_db()
    # Find teachers with is_verified = False
    teachers_cursor = db.teachers.find({"is_verified": False})
    pending_list = []
    for t in teachers_cursor:
        t["id"] = str(t["_id"])
        # Fetch user profile details
        usr = User.get_by_id(t["user_id"])
        if usr:
            t["username"] = usr.username
            t["email"] = usr.email
            t["name"] = usr.profile.get("name", "")
            t["phone"] = usr.profile.get("phone", "")
        else:
            t["username"] = "Unknown"
            t["email"] = ""
            t["name"] = "Unknown"
            t["phone"] = ""
        pending_list.append(t)

    return render_template("admin/pending_teachers.html", teachers=pending_list)

@admin_bp.route("/approve-teacher/<teacher_id>", methods=["POST"])
@login_required
def approve_teacher(teacher_id):
    if current_user.role != "admin":
        return redirect(url_for("auth.dashboard_redirect"))

    teacher = Teacher.get_by_id(teacher_id)
    if teacher:
        teacher.verify(True)
        flash("Teacher approved successfully!", "success")
    else:
        flash("Teacher not found.", "danger")

    return redirect(url_for("admin.pending_teachers"))

@admin_bp.route("/reject-teacher/<teacher_id>", methods=["POST"])
@login_required
def reject_teacher(teacher_id):
    if current_user.role != "admin":
        return redirect(url_for("auth.dashboard_redirect"))

    teacher = Teacher.get_by_id(teacher_id)
    if teacher:
        db = get_db()
        # Delete from teacher model and user model
        db.teachers.delete_one({"_id": ObjectId(teacher_id)})
        db.users.delete_one({"_id": ObjectId(teacher.user_id)})
        flash("Teacher registration rejected and account deleted.", "info")
    else:
        flash("Teacher not found.", "danger")

    return redirect(url_for("admin.pending_teachers"))

@admin_bp.route("/refund", methods=["GET", "POST"])
@login_required
def refund():
    if current_user.role != "admin":
        return redirect(url_for("auth.dashboard_redirect"))

    db = get_db()

    if request.method == "POST":
        booking_id = request.form.get("booking_id", "").strip()

        if not booking_id:
            flash("Booking ID is required.", "danger")
            return redirect(url_for("admin.refund"))

        booking = Booking.get_by_id(booking_id)
        if not booking:
            flash("Booking not found.", "danger")
            return redirect(url_for("admin.refund"))

        if booking.status == "cancelled":
            flash("This booking is already cancelled/refunded.", "warning")
            return redirect(url_for("admin.refund"))

        # Refund full points used by the student (the full amount they paid)
        refund_points = booking.points_used
        student = User.get_by_id(booking.student_id)
        if student:
            student.update_wallet(refund_points)
            # Create transaction record for refund (as credit to student)
            Transaction.create_transaction(
                user_id=student.id,
                type_str="refund",
                points=refund_points,
                amount=0,
                status="success"
            )

        # Mark booking as cancelled
        booking.cancel_booking()

        # Decrement current_students from class and revert class status to available if needed
        cls = ClassModel.get_by_id(booking.class_id)
        if cls:
            new_current = max(0, cls.current_students - 1)
            updates = {"current_students": new_current}
            if cls.status == "booked":
                updates["status"] = "available"
            db.classes.update_one(
                {"_id": ObjectId(cls.id)},
                {"$set": updates}
            )

        flash("Booking cancelled and points successfully refunded to the student's wallet.", "success")
        return redirect(url_for("admin.refund"))

    # GET list of active bookings
    bookings_cursor = db.bookings.find({"status": "confirmed"}).sort("created_at", -1)
    bookings_list = []
    for bk in bookings_cursor:
        bk["id"] = str(bk["_id"])
        # Fetch details
        usr = User.get_by_id(bk["student_id"])
        bk["student_name"] = usr.profile.get("name", "Student") if usr else "Student"
        bk["student_email"] = usr.email if usr else ""

        cls = ClassModel.get_by_id(bk["class_id"])
        if cls:
            bk["class_date"] = cls.date
            bk["class_time"] = cls.time
            bk["class_type"] = cls.class_type
        else:
            bk["class_date"] = "N/A"
            bk["class_time"] = "N/A"
            bk["class_type"] = "N/A"

        bookings_list.append(bk)

    return render_template("admin/refund.html", bookings=bookings_list)

@admin_bp.route("/toggle-user-status/<user_id>", methods=["POST"])
@login_required
def toggle_user_status(user_id):
    if current_user.role != "admin":
        return redirect(url_for("auth.dashboard_redirect"))

    if str(current_user.id) == str(user_id):
        flash("You cannot restrict or disable your own administrator account.", "danger")
        return redirect(url_for("admin.users"))

    db = get_db()
    user_data = db.users.find_one({"_id": ObjectId(user_id)})
    if user_data:
        current_status = user_data.get("is_disabled", False)
        new_status = not current_status
        db.users.update_one({"_id": ObjectId(user_id)}, {"$set": {"is_disabled": new_status}})
        status_str = "restricted" if new_status else "restored"
        flash(f"User account '{user_data['username']}' has been successfully {status_str}.", "success")
    else:
        flash("User not found.", "danger")

    return redirect(url_for("admin.users"))

@admin_bp.route("/bookings")
@login_required
def bookings():
    if current_user.role != "admin":
        return redirect(url_for("auth.dashboard_redirect"))

    db = get_db()
    bookings_cursor = db.bookings.find({}).sort("created_at", -1)
    bookings_list = []
    for bk in bookings_cursor:
        bk["id"] = str(bk["_id"])
        # Fetch details
        usr = User.get_by_id(bk["student_id"])
        bk["student_name"] = usr.profile.get("name", "Student") if usr else "Student"
        bk["student_email"] = usr.email if usr else ""

        cls = ClassModel.get_by_id(bk["class_id"])
        if cls:
            bk["class_date"] = cls.date
            bk["class_time"] = cls.time
            bk["class_type"] = cls.class_type
            bk["subject"] = cls.subject
        else:
            bk["class_date"] = "N/A"
            bk["class_time"] = "N/A"
            bk["class_type"] = "N/A"
            bk["subject"] = "Math"

        bookings_list.append(bk)

    return render_template("admin/bookings.html", bookings=bookings_list)
