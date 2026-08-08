from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from bson import ObjectId
import datetime
from models import get_db
from models.teacher import Teacher
from models.user import User
from models.class_model import ClassModel
from models.booking import Booking
from models.transaction import Transaction
from utils.validators import validate_class_timing

teacher_bp = Blueprint("teacher", __name__)

@teacher_bp.route("/dashboard")
@login_required
def dashboard():
    if current_user.role not in ["teacher", "admin"]:
        return redirect(url_for("auth.dashboard_redirect"))

    teacher = Teacher.get_by_user_id(current_user.id)
    if not teacher:
        flash("Teacher profile not found.", "danger")
        return redirect(url_for("auth.logout"))

    return render_template("teacher/dashboard.html", teacher=teacher, current_user=current_user)

@teacher_bp.route("/manage-classes", methods=["GET", "POST"])
@login_required
def manage_classes():
    if current_user.role not in ["teacher", "admin"]:
        return redirect(url_for("auth.dashboard_redirect"))

    teacher = Teacher.get_by_user_id(current_user.id)
    if not teacher:
        flash("Teacher profile not found.", "danger")
        return redirect(url_for("auth.logout"))

    db = get_db()

    if request.method == "POST":
        # Create class
        date = request.form.get("date", "").strip()
        time = request.form.get("time", "").strip()
        class_type = request.form.get("class_type", "1-on-1").strip()
        board = request.form.get("board", "CBSE").strip()
        max_students = int(request.form.get("max_students", 1))

        # Timing validation
        if not validate_class_timing(time):
            flash("Invalid start time selected.", "danger")
            return redirect(url_for("teacher.manage_classes"))

        # Subject is Math only
        subject = "Math"

        try:
            ClassModel.create_class(
                teacher_id=teacher.id,
                date=date,
                time=time,
                class_type=class_type,
                board=board,
                max_students=max_students,
                subject=subject
            )
            flash("Class created successfully!", "success")
        except Exception as e:
            flash(f"Error creating class: {str(e)}", "danger")

        return redirect(url_for("teacher.manage_classes"))

    # GET list of classes created by teacher
    classes_cursor = db.classes.find({"teacher_id": ObjectId(teacher.id)}).sort("date", -1)
    classes_list = []
    for cls in classes_cursor:
        cls["id"] = str(cls["_id"])
        classes_list.append(cls)

    return render_template("teacher/manage_classes.html", classes=classes_list, teacher=teacher)

@teacher_bp.route("/earnings")
@login_required
def earnings():
    if current_user.role not in ["teacher", "admin"]:
        return redirect(url_for("auth.dashboard_redirect"))

    teacher = Teacher.get_by_user_id(current_user.id)
    if not teacher:
        return redirect(url_for("auth.logout"))

    db = get_db()
    # Fetch all transactions of type 'teacher_earning' for this teacher user ID
    transactions_cursor = db.transactions.find({
        "user_id": ObjectId(current_user.id),
        "type": "teacher_earning"
    }).sort("created_at", -1)

    earnings_list = []
    for tx in transactions_cursor:
        tx["id"] = str(tx["_id"])
        earnings_list.append(tx)

    return render_template("teacher/earnings.html", teacher=teacher, earnings=earnings_list)

@teacher_bp.route("/complete-class/<class_id>", methods=["POST"])
@login_required
def complete_class(class_id):
    if current_user.role not in ["teacher", "admin"]:
        return redirect(url_for("auth.dashboard_redirect"))

    teacher = Teacher.get_by_user_id(current_user.id)
    if not teacher:
        return redirect(url_for("auth.logout"))

    # Check verification status
    if not teacher.is_verified:
        flash("Your account must be verified by an admin to complete classes and receive earnings.", "warning")
        return redirect(url_for("teacher.manage_classes"))

    cls = ClassModel.get_by_id(class_id)
    if not cls or cls.teacher_id != teacher.id:
        flash("Class not found.", "danger")
        return redirect(url_for("teacher.manage_classes"))

    if cls.status == "completed":
        flash("Class is already completed.", "info")
        return redirect(url_for("teacher.manage_classes"))

    # Mark class as completed
    cls.mark_completed()

    # Update bookings status to completed
    db = get_db()
    db.bookings.update_many(
        {"class_id": ObjectId(class_id), "status": "confirmed"},
        {"$set": {"status": "completed"}}
    )

    # Teacher receives points (10 for 1-on-1, 5 per student for group if we do group billing, or standard points_required * students)
    # The requirement says "teacher's earnings (points)".
    # Let's credit the teacher based on: points_required * current_students
    earned_points = cls.points_required * max(1, cls.current_students)

    # Credit points to teacher user profile (wallet or dedicated earnings counters)
    # Teacher earnings points go directly to the teacher's User wallet so they can see or cash out, or we increment total_points
    teacher.add_earnings(earned_points)

    # Also optionally add points to the teacher's User wallet
    teacher_user = User.get_by_id(teacher.user_id)
    if teacher_user:
        teacher_user.update_wallet(earned_points)
        # Create a transaction log
        Transaction.create_transaction(
            user_id=teacher_user.id,
            type_str="teacher_earning",
            points=earned_points,
            amount=0,
            status="success"
        )

    flash(f"Class marked completed! Earned {earned_points} points.", "success")
    return redirect(url_for("teacher.manage_classes"))
