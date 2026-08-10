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

@teacher_bp.route("/availability", methods=["GET", "POST"])
@login_required
def availability():
    if current_user.role not in ["teacher", "admin"]:
        return redirect(url_for("auth.dashboard_redirect"))
    teacher = Teacher.get_by_user_id(current_user.id)
    if not teacher:
        flash("Teacher profile not found.", "danger")
        return redirect(url_for("auth.logout"))

    if request.method == "POST":
        days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        availability_data = {}
        for day in days:
            slots_raw = request.form.get(day, "").strip()
            if slots_raw:
                slots = [s.strip() for s in slots_raw.split(",") if s.strip()]
                availability_data[day] = slots
            else:
                availability_data[day] = []
        teacher.update_availability(availability_data)
        flash("Availability updated successfully!", "success")
        return redirect(url_for("teacher.dashboard"))

    return render_template("teacher/availability.html", teacher=teacher, teacher_availability=teacher.availability)

@teacher_bp.route("/dashboard")
@login_required
def dashboard():
    if current_user.role not in ["teacher", "admin"]:
        return redirect(url_for("auth.dashboard_redirect"))

    teacher = Teacher.get_by_user_id(current_user.id)
    if not teacher:
        flash("Teacher profile not found.", "danger")
        return redirect(url_for("auth.logout"))

    db = get_db()
    # Fetch some summary stats for the teacher dashboard
    created_classes_count = db.classes.count_documents({"teacher_id": ObjectId(teacher.id)})
    completed_classes_count = db.classes.count_documents({"teacher_id": ObjectId(teacher.id), "status": "completed"})
    active_bookings_count = db.bookings.count_documents({"teacher_id": ObjectId(teacher.id), "status": "confirmed"})

    # Fetch pending group requests
    from models.group import GroupModel
    groups_cursor = db.groups.find({
        "teacher_id": ObjectId(teacher.id),
        "status": "scheduled"
    }).sort("updated_at", -1)

    pending_groups_list = []
    for g in groups_cursor:
        g_model = GroupModel(g)
        creator = User.get_by_id(g_model.created_by)
        g_model.creator_name = creator.profile.get("name") or creator.username if creator else "Student"
        pending_groups_list.append(g_model)

    from models.notification import Notification
    announcements = Notification.get_announcements_for_user("teacher")

    return render_template(
        "teacher/dashboard.html",
        teacher=teacher,
        current_user=current_user,
        created_classes_count=created_classes_count,
        completed_classes_count=completed_classes_count,
        active_bookings_count=active_bookings_count,
        announcements=announcements,
        pending_groups=pending_groups_list
    )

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

        # Charges inputted by the teacher
        points_required = request.form.get("points_required")
        if points_required:
            try:
                points_required = int(points_required)
            except ValueError:
                points_required = 10 if class_type == "1-on-1" else 5
        else:
            points_required = 10 if class_type == "1-on-1" else 5

        # Timing validation
        if not validate_class_timing(time):
            flash("Invalid time format. Please enter a valid time (HH:MM).", "danger")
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
                subject=subject,
                points_required=points_required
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

    # Fetch active student bookings for tracking
    bookings_cursor = db.bookings.find({"teacher_id": ObjectId(teacher.id)}).sort("created_at", -1)
    active_bookings = []
    booking_history = []

    for bk in bookings_cursor:
        bk["id"] = str(bk["_id"])
        # Student info
        student_user = User.get_by_id(bk["student_id"])
        if student_user:
            bk["student_name"] = student_user.profile.get("name") or student_user.username
            bk["student_email"] = student_user.email
            bk["student_phone"] = student_user.profile.get("phone") or "N/A"
        else:
            bk["student_name"] = "Registered Student"
            bk["student_email"] = "N/A"
            bk["student_phone"] = "N/A"

        # Class info
        cls_data = db.classes.find_one({"_id": bk["class_id"]})
        if cls_data:
            bk["class_date"] = cls_data.get("date")
            bk["class_time"] = cls_data.get("time")
            bk["class_type"] = cls_data.get("class_type")
            bk["points_required"] = cls_data.get("points_required")
            bk["subject"] = cls_data.get("subject")
            bk["class_status"] = cls_data.get("status")
            bk["query"] = cls_data.get("query", "")
        else:
            bk["class_date"] = "N/A"
            bk["class_time"] = "N/A"
            bk["class_type"] = "1-on-1"
            bk["points_required"] = 10
            bk["subject"] = "Math"
            bk["class_status"] = "cancelled"
            bk["query"] = ""

        if bk.get("status") == "confirmed":
            active_bookings.append(bk)
        else:
            booking_history.append(bk)

    return render_template(
        "teacher/manage_classes.html",
        classes=classes_list,
        teacher=teacher,
        active_bookings=active_bookings,
        booking_history=booking_history
    )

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

    # Teacher receives points inputted at class creation times max current_students
    earned_points = cls.points_required * max(1, cls.current_students)

    # Credit points to teacher user profile (wallet or dedicated earnings counters)
    teacher.add_earnings(earned_points)

    # Also credit points to the teacher's User wallet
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
