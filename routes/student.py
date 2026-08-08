from flask import Blueprint, render_template, redirect, url_for, request, flash, current_app
from flask_login import login_required, current_user
from bson import ObjectId
import datetime
from models import get_db
from models.class_model import ClassModel
from models.booking import Booking
from models.transaction import Transaction
from models.user import User
from models.teacher import Teacher
from models.idempotency import Idempotency
from services.idempotency import generate_request_id
from services.calendar import sync_booking_to_google_calendar
from utils.validators import validate_class_timing

student_bp = Blueprint("student", __name__)

@student_bp.route("/dashboard")
@login_required
def dashboard():
    if current_user.role != "student":
        return redirect(url_for("auth.dashboard_redirect"))

    import os
    from config import Config
    db = get_db()

    # If IS_TEST is active, dynamically seed/upsert mock test sessions under the admin teacher
    if Config.IS_TEST:
        admin_email = os.environ.get("ADMIN_EMAIL", "admin@tutorhub.com").lower().strip()
        admin_user = User.get_by_email(admin_email)
        if admin_user:
            admin_teacher = Teacher.get_by_user_id(admin_user.id)
            if admin_teacher:
                test_1 = db.classes.find_one({"is_test": True, "class_type": "1-on-1"})
                if not test_1:
                    db.classes.insert_one({
                        "teacher_id": ObjectId(admin_teacher.id),
                        "date": "2026-12-15",
                        "time": "09:30",
                        "class_type": "1-on-1",
                        "subject": "Math",
                        "board": "CBSE",
                        "points_required": 10,
                        "current_students": 0,
                        "max_students": 1,
                        "status": "available",
                        "is_test": True
                    })
                test_2 = db.classes.find_one({"is_test": True, "class_type": "Group"})
                if not test_2:
                    db.classes.insert_one({
                        "teacher_id": ObjectId(admin_teacher.id),
                        "date": "2026-12-18",
                        "time": "11:00",
                        "class_type": "Group",
                        "subject": "Math",
                        "board": "ICSE",
                        "points_required": 5,
                        "current_students": 0,
                        "max_students": 10,
                        "status": "available",
                        "is_test": True
                    })

    # 1. Mood-Based Greeting
    now_hour = datetime.datetime.now().hour
    if 5 <= now_hour < 12:
        greeting_text = f"Good morning, {current_user.profile.get('name') or current_user.username} ☀️"
    elif 12 <= now_hour < 17:
        greeting_text = f"Good afternoon, {current_user.profile.get('name') or current_user.username} 🌤️"
    elif 17 <= now_hour < 21:
        greeting_text = f"Good evening, {current_user.profile.get('name') or current_user.username} 🌙"
    else:
        greeting_text = f"Late night studying, {current_user.profile.get('name') or current_user.username} 🌟"

    # 2. Gamified Level Progress
    pts = current_user.wallet.get("points", 0)
    if pts < 50:
        current_level = 1
        next_level = 2
        points_needed = 50
        points_away = 50 - pts
        progress_percent = (pts / 50) * 100
    elif pts < 150:
        current_level = 2
        next_level = 3
        points_needed = 150
        points_away = 150 - pts
        progress_percent = ((pts - 50) / 100) * 100
    else:
        current_level = 3
        next_level = 4
        points_needed = 300
        points_away = max(0, 300 - pts)
        progress_percent = min(100, ((pts - 150) / 150) * 100)

    # 3. View available classes
    query = {"status": "available"}
    if not Config.IS_TEST:
        query["is_test"] = {"$ne": True}

    classes_cursor = db.classes.find(query)
    available_classes = []
    for cls in classes_cursor:
        teacher = Teacher.get_by_id(cls["teacher_id"])
        if teacher:
            teacher_user = User.get_by_id(teacher.user_id)
            cls["teacher_name"] = teacher_user.profile["name"] if teacher_user else "Teacher"
            cls["teacher_rating"] = teacher.rating if hasattr(teacher, 'rating') else 4.9
            cls["teacher_qualification"] = teacher.qualification if hasattr(teacher, 'qualification') else "Certified Tutor"
        else:
            cls["teacher_name"] = "Teacher"
            cls["teacher_rating"] = 4.9
            cls["teacher_qualification"] = "Certified Tutor"
        cls["id"] = str(cls["_id"])
        available_classes.append(cls)

    # 4. Class Recommendations based on previous bookings
    # Fetch student's booked classes to find active subjects/teachers
    previous_bookings = list(db.bookings.find({"student_id": ObjectId(current_user.id), "status": "confirmed"}))
    booked_subjects = set()
    booked_teachers = set()

    for b in previous_bookings:
        cls_info = db.classes.find_one({"_id": b["class_id"]})
        if cls_info:
            booked_subjects.add(cls_info.get("subject", "Math"))
            booked_teachers.add(cls_info.get("teacher_id"))

    recommendations = []
    # If student has booked classes, recommend other classes with the same subject or same teacher
    for ac in available_classes:
        is_rec = False
        rec_reason = ""
        if ac.get("subject") in booked_subjects:
            is_rec = True
            rec_reason = f"Based on your interest in {ac.get('subject')}"
        elif ac.get("teacher_id") in booked_teachers:
            is_rec = True
            rec_reason = "From a teacher you booked before"
        elif not booked_subjects:
            # Fallback recommendation for new users
            is_rec = True
            rec_reason = "Popular choice among top students"

        if is_rec and len(recommendations) < 3:
            ac_copy = dict(ac)
            ac_copy["rec_reason"] = rec_reason
            recommendations.append(ac_copy)

    return render_template(
        "student/dashboard.html",
        available_classes=available_classes,
        recommendations=recommendations,
        greeting_text=greeting_text,
        current_level=current_level,
        next_level=next_level,
        points_away=points_away,
        progress_percent=progress_percent,
        current_user=current_user
    )

@student_bp.route("/book/<class_id>", methods=["GET", "POST"])
@login_required
def book_class(class_id):
    from config import Config
    from services.razorpay import create_razorpay_order, verify_payment_signature
    from werkzeug.utils import secure_filename
    import uuid
    import os

    if current_user.role != "student":
        return redirect(url_for("auth.dashboard_redirect"))

    cls = ClassModel.get_by_id(class_id)
    if not cls:
        flash("Class not found.", "danger")
        return redirect(url_for("student.dashboard"))

    # Get teacher name
    teacher = Teacher.get_by_id(cls.teacher_id)
    teacher_user = User.get_by_id(teacher.user_id) if teacher else None
    teacher_name = teacher_user.profile["name"] if teacher_user else "Teacher"
    teacher_qualification = teacher.qualification if (teacher and hasattr(teacher, 'qualification')) else "Certified Tutor"

    # Generate a Razorpay order for direct payment
    order = create_razorpay_order(cls.points_required)

    if request.method == "POST":
        query = request.form.get("query", "").strip()
        request_id = request.form.get("request_id", "").strip()
        payment_method = request.form.get("payment_method", "wallet").strip()

        if not query:
            flash("Please enter a query or topic description.", "danger")
            return render_template(
                "student/book_class.html",
                cls=cls,
                teacher_name=teacher_name,
                teacher_qualification=teacher_qualification,
                request_id=request_id or generate_request_id(),
                order=order,
                razorpay_key_id=Config.RAZORPAY_KEY_ID
            )

        # Handle optional local file upload
        photo_url = ""
        photo_file = request.files.get("photo_file")
        if photo_file and photo_file.filename != '':
            uploads_dir = os.path.join(current_app.root_path, "static", "uploads")
            if not os.path.exists(uploads_dir):
                os.makedirs(uploads_dir)
            filename = secure_filename(photo_file.filename)
            unique_filename = f"{uuid.uuid4().hex}_{filename}"
            file_path = os.path.join(uploads_dir, unique_filename)
            photo_file.save(file_path)
            photo_url = url_for("static", filename=f"uploads/{unique_filename}")

        # Prevent double-booking / idempotency check
        if request_id:
            dup_response = Idempotency.check_and_set(request_id, current_user.id, "book_class")
            if dup_response and dup_response.get("processed"):
                flash("This booking request was already processed.", "info")
                return redirect(url_for("student.my_bookings"))

        # Class timing validation
        # timing input format validation
        if not validate_class_timing(cls.time):
            flash("Invalid class start time.", "danger")
            return redirect(url_for("student.dashboard"))

        required_points = cls.points_required
        student_user = User.get_by_id(current_user.id)

        # Handle payments and ensure balance never goes negative
        if payment_method == "razorpay":
            payment_id = request.form.get("razorpay_payment_id", "").strip()
            order_id = request.form.get("razorpay_order_id", "").strip()
            signature = request.form.get("razorpay_signature", "").strip()

            try:
                is_valid = verify_payment_signature(payment_id, order_id, signature)
                if not is_valid:
                    raise ValueError("Payment signature verification failed.")
            except Exception as e:
                flash(f"Payment Verification Failed: {str(e)}", "danger")
                return redirect(url_for("student.book_class", class_id=class_id))

            # Credit points to wallet first to avoid any negative balance
            student_user.update_wallet(required_points)

            # Record points purchase transaction
            Transaction.create_transaction(
                user_id=student_user.id,
                type_str="points_purchase",
                points=required_points,
                amount=required_points, # 1 point = 1 rupee
                razorpay_received=required_points * 0.98,
                razorpay_order_id=order_id,
                status="success"
            )
        else:
            # Wallet points option
            if student_user.wallet.get("points", 0) < required_points:
                flash("Insufficient wallet points. Please pay directly or buy points.", "danger")
                return redirect(url_for("student.book_class", class_id=class_id))

        # Check if student is already booked for this class
        db = get_db()
        existing_booking = db.bookings.find_one({
            "class_id": ObjectId(class_id),
            "student_id": ObjectId(current_user.id),
            "status": "confirmed"
        })
        if existing_booking:
            # If they paid via Razorpay, we've already credited the points, so they keep the points and we alert them.
            flash("You have already booked this class.", "warning")
            return redirect(url_for("student.my_bookings"))

        # Deduct points from student's wallet (This is safe and won't go negative since we verified wallet or credited points)
        student_user.update_wallet(-required_points)

        # Log transaction for point deduction
        Transaction.create_transaction(
            user_id=student_user.id,
            type_str="class_booking",
            points=-required_points,
            amount=0,
            status="success"
        )

        # Increment current student count and set query/photo
        cls.increment_student_count(query=query, photo_url=photo_url)

        # Create booking
        booking = Booking.create_booking(
            class_id=cls.id,
            student_id=student_user.id,
            teacher_id=cls.teacher_id,
            points_used=required_points
        )

        # Idempotency response store
        if request_id:
            Idempotency.check_and_set(request_id, current_user.id, "book_class", response_data={"booking_id": booking.id})

        # Sync Google Calendar if Teacher is connected
        try:
            sync_booking_to_google_calendar(booking, cls, student_user, teacher_user)
        except Exception as e:
            # Silently log errors for external API sync but let booking succeed
            print(f"Google Calendar Sync Error: {e}")

        # Trigger SocketIO notification if applicable
        try:
            from app import socketio
            socketio.emit("notification", {
                "message": f"New booking: Student {student_user.profile['name']} booked your {cls.class_type} class."
            }, room=str(teacher_user.id) if teacher_user else None)
        except Exception:
            pass

        flash("Class booked successfully! Added to your schedule.", "success")
        return redirect(url_for("student.my_bookings", success="true"))

    return render_template(
        "student/book_class.html",
        cls=cls,
        teacher_name=teacher_name,
        teacher_qualification=teacher_qualification,
        request_id=generate_request_id(),
        order=order,
        razorpay_key_id=Config.RAZORPAY_KEY_ID
    )

@student_bp.route("/my-bookings")
@login_required
def my_bookings():
    if current_user.role != "student":
        return redirect(url_for("auth.dashboard_redirect"))

    db = get_db()
    # Find bookings
    bookings_cursor = db.bookings.find({"student_id": ObjectId(current_user.id)}).sort("created_at", -1)
    bookings_list = []
    for bk in bookings_cursor:
        cls_data = db.classes.find_one({"_id": bk["class_id"]})
        if cls_data:
            bk["class_date"] = cls_data["date"]
            bk["class_time"] = cls_data["time"]
            bk["class_type"] = cls_data.get("class_type", "1-on-1")
            bk["subject"] = cls_data.get("subject", "Math")
            bk["class_status"] = cls_data.get("status", "available")

            teacher = Teacher.get_by_id(cls_data["teacher_id"])
            if teacher:
                teacher_user = User.get_by_id(teacher.user_id)
                bk["teacher_name"] = teacher_user.profile["name"] if teacher_user else "Teacher"
                bk["teacher_qualification"] = teacher.qualification if hasattr(teacher, 'qualification') else "Certified Tutor"
            else:
                bk["teacher_name"] = "Teacher"
                bk["teacher_qualification"] = "Certified Tutor"
        else:
            bk["class_date"] = "Unknown"
            bk["class_time"] = "Unknown"
            bk["class_type"] = "1-on-1"
            bk["subject"] = "Math"
            bk["class_status"] = "cancelled"
            bk["teacher_name"] = "Teacher"

        bk["id"] = str(bk["_id"])
        bookings_list.append(bk)

    from config import Config
    meet_link = Config.MEET_LINK
    return render_template("student/my_bookings.html", bookings=bookings_list, meet_link=meet_link)
