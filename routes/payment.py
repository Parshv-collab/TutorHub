from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify
from flask_login import login_required, current_user
from bson import ObjectId
from models import get_db
from models.user import User
from models.transaction import Transaction
from services.razorpay import create_razorpay_order, verify_payment_signature, fetch_payment_details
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

        # Record actual received amount directly from the Razorpay payment object
        try:
            payment_details = fetch_payment_details(payment_id, amount_in_rs=amount)
            amount_paise = payment_details.get("amount", amount * 100)
            fee_paise = payment_details.get("fee", 0)
            razorpay_received = (amount_paise - fee_paise) / 100.0
        except Exception as e:
            # Safe fallback if fetching fails
            razorpay_received = amount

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

@payment_bp.route("/webhook", methods=["POST"])
def webhook():
    # Webhook for asynchronous payment verification
    # Razorpay payload containing checkout updates
    # We return standard 200 response to acknowledge receipt
    return jsonify({"status": "received"}), 200
