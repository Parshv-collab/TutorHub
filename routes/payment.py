from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify
from flask_login import login_required, current_user
from bson import ObjectId
from models import get_db
from models.user import User
from models.transaction import Transaction
from services.razorpay import create_razorpay_order, verify_payment_signature
from config import Config

payment_bp = Blueprint("payment", __name__)

@payment_bp.route("/buy-points", methods=["GET", "POST"])
@login_required
def buy_points():
    if current_user.role != "student":
        return redirect(url_for("auth.dashboard_redirect"))

    if request.method == "POST":
        amount = int(request.form.get("amount", 500))
        # Points: ₹500 = 50 points, ₹1000 = 100 points, ₹2000 = 200 points
        if amount not in [500, 1000, 2000]:
            flash("Invalid package amount selected.", "danger")
            return redirect(url_for("payment.buy_points"))

        points_to_credit = amount // 10
        order = create_razorpay_order(amount)

        # We will render the script payload or pass it to buy_points.html
        return render_template(
            "student/buy_points.html",
            order=order,
            amount=amount,
            points=points_to_credit,
            razorpay_key_id=Config.RAZORPAY_KEY_ID,
            current_user=current_user
        )

    return render_template("student/buy_points.html", current_user=current_user)

@payment_bp.route("/payment-callback", methods=["POST"])
@login_required
def payment_callback():
    payment_id = request.form.get("razorpay_payment_id")
    order_id = request.form.get("razorpay_order_id")
    signature = request.form.get("razorpay_signature")
    amount = int(request.form.get("amount", 0))
    points = int(request.form.get("points", 0))

    # Verify signature - strictly handle exception and don't bypass errors
    try:
        is_valid = verify_payment_signature(payment_id, order_id, signature)
        if not is_valid:
            raise ValueError("Invalid signature validation status.")
    except Exception as e:
        flash(f"Payment Signature Verification Failed: {str(e)}", "danger")
        return redirect(url_for("student.dashboard"))

    # Update user wallet points
    student = User.get_by_id(current_user.id)
    if student:
        student.update_wallet(points)

        # Record received amount after 2% cut (₹ amount * 0.98)
        razorpay_received = amount * 0.98

        # Create transaction record
        Transaction.create_transaction(
            user_id=student.id,
            type_str="points_purchase",
            points=points,
            amount=amount,
            razorpay_received=razorpay_received,
            razorpay_order_id=order_id,
            status="success"
        )

        # Emit SocketIO notification if applicable
        try:
            from app import socketio
            socketio.emit("notification", {
                "message": f"Successfully purchased {points} points!"
            }, room=str(student.id))
        except Exception:
            pass

        flash(f"Payment successful! Credited {points} points to your wallet.", "success")
    else:
        flash("User not found.", "danger")

    return redirect(url_for("student.dashboard"))

@payment_bp.route("/api/payment/create-direct-order", methods=["POST"])
@login_required
def create_direct_order():
    data = request.get_json() or {}
    points_required = int(data.get("points", 10))
    # Convert points to rupees (1 point = 1 rupee)
    amount_rupees = points_required * Config.POINTS_PER_RUPEE

    order = create_razorpay_order(amount_rupees)
    return jsonify({
        "order_id": order.get("id"),
        "amount": amount_rupees,
        "razorpay_key_id": Config.RAZORPAY_KEY_ID
    })

@payment_bp.route("/direct-class-payment", methods=["POST"])
@login_required
def direct_class_payment():
    from models.class_model import ClassModel
    from models.booking import Booking
    from services.calendar import sync_booking_to_google_calendar
    from models.teacher import Teacher
    from flask import current_app
    import os
    import datetime
    from werkzeug.utils import secure_filename

    class_id = request.form.get("class_id")
    query = request.form.get("query", "").strip()
    payment_id = request.form.get("razorpay_payment_id")
    order_id = request.form.get("razorpay_order_id")
    signature = request.form.get("razorpay_signature")
    amount = int(request.form.get("amount", 0))
    points = int(request.form.get("points", 0))

    # Handle file upload from device
    photo_url = ""
    photo_file = request.files.get("photo")
    if photo_file and photo_file.filename:
        try:
            upload_dir = os.path.join(current_app.root_path, "static", "uploads")
            os.makedirs(upload_dir, exist_ok=True)
            filename = secure_filename(photo_file.filename)
            filename = f"{int(datetime.datetime.now().timestamp())}_{filename}"
            photo_file.save(os.path.join(upload_dir, filename))
            photo_url = f"/static/uploads/{filename}"
        except Exception as e:
            print(f"Error saving uploaded photo: {e}")

    # Verify signature
    try:
        is_valid = verify_payment_signature(payment_id, order_id, signature)
        if not is_valid:
            raise ValueError("Invalid signature validation status.")
    except Exception as e:
        flash(f"Payment Signature Verification Failed: {str(e)}", "danger")
        return redirect(url_for("student.dashboard"))

    # Update user wallet points
    student = User.get_by_id(current_user.id)
    if not student:
        flash("User not found.", "danger")
        return redirect(url_for("student.dashboard"))

    # Credit points first to wallet
    student.update_wallet(points)

    # Immediately deduct points for the class booking
    student.update_wallet(-points)

    # Record direct transaction details
    Transaction.create_transaction(
        user_id=student.id,
        type_str="points_purchase",
        points=points,
        amount=amount,
        razorpay_received=amount * 0.98,
        razorpay_order_id=order_id,
        status="success"
    )

    Transaction.create_transaction(
        user_id=student.id,
        type_str="class_booking",
        points=-points,
        amount=0,
        status="success"
    )

    # Book class logic
    cls = ClassModel.get_by_id(class_id)
    if not cls:
        flash("Class not found.", "danger")
        return redirect(url_for("student.dashboard"))

    cls.increment_student_count(query=query, photo_url=photo_url)

    booking = Booking.create_booking(
        class_id=cls.id,
        student_id=student.id,
        teacher_id=cls.teacher_id,
        points_used=points
    )

    # Sync calendar
    teacher = Teacher.get_by_id(cls.teacher_id)
    teacher_user = User.get_by_id(teacher.user_id) if teacher else None
    try:
        sync_booking_to_google_calendar(booking, cls, student, teacher_user)
    except Exception as e:
        print(f"Google Calendar Sync Error: {e}")

    flash("Direct Payment Successful! Class booked successfully.", "success")
    return redirect(url_for("student.booking_confirmation", booking_id=booking.id))

@payment_bp.route("/webhook", methods=["POST"])
def webhook():
    # Webhook for asynchronous payment verification
    # Razorpay payload containing checkout updates
    # We return standard 200 response to acknowledge receipt
    return jsonify({"status": "received"}), 200
