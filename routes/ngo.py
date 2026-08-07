from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from bson import ObjectId
import datetime
from models import get_db
from models.user import User

ngo_bp = Blueprint("ngo", __name__)

@ngo_bp.route("/dashboard", methods=["GET", "POST"])
@login_required
def dashboard():
    if current_user.role != "ngo_partner":
        return redirect(url_for("auth.dashboard_redirect"))

    db = get_db()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").lower().strip()
        phone = request.form.get("phone", "").strip()

        if not name or not email:
            flash("Student Name and Email are required.", "danger")
            return redirect(url_for("ngo.dashboard"))

        # Check if already referred by this NGO
        existing = db.referrals.find_one({
            "ngo_id": ObjectId(current_user.id),
            "email": email
        })
        if existing:
            flash("This student email has already been referred by you.", "warning")
            return redirect(url_for("ngo.dashboard"))

        # Check if the referred student is already registered on TutorHub
        student_user = User.get_by_email(email)
        status = "enrolled" if (student_user and student_user.role == "student") else "pending"

        db.referrals.insert_one({
            "ngo_id": ObjectId(current_user.id),
            "name": name,
            "email": email,
            "phone": phone,
            "status": status,
            "created_at": datetime.datetime.now(datetime.timezone.utc)
        })

        flash(f"Student referral for '{name}' submitted successfully!", "success")
        return redirect(url_for("ngo.dashboard"))

    # GET: Retrieve referrals and sync statuses dynamically
    referrals_cursor = db.referrals.find({"ngo_id": ObjectId(current_user.id)}).sort("created_at", -1)
    referrals_list = []

    total_referrals = 0
    enrolled_count = 0
    pending_count = 0
    total_classes_sponsored = 0

    # Get all registered referred students to compute total classes completed
    referred_emails = []

    for ref in referrals_cursor:
        ref["id"] = str(ref["_id"])
        referred_emails.append(ref["email"])

        # Live Sync: Check if student has registered in the meantime
        if ref["status"] == "pending":
            student_user = User.get_by_email(ref["email"])
            if student_user and student_user.role == "student":
                db.referrals.update_one({"_id": ref["_id"]}, {"$set": {"status": "enrolled"}})
                ref["status"] = "enrolled"

        total_referrals += 1
        if ref["status"] == "enrolled":
            enrolled_count += 1
        else:
            pending_count += 1

        referrals_list.append(ref)

    # Compute total classes sponsored by finding matching user accounts and checking bookings
    if referred_emails:
        registered_referred_users = list(db.users.find({
            "email": {"$in": referred_emails},
            "role": "student"
        }))
        referred_user_ids = [u["_id"] for u in registered_referred_users]
        if referred_user_ids:
            total_classes_sponsored = db.bookings.count_documents({
                "student_id": {"$in": referred_user_ids},
                "status": "confirmed"
            })

    enrollment_rate = round((enrolled_count / total_referrals * 100), 1) if total_referrals > 0 else 0

    return render_template(
        "ngo/dashboard.html",
        referrals=referrals_list,
        total_referrals=total_referrals,
        enrolled_count=enrolled_count,
        pending_count=pending_count,
        enrollment_rate=enrollment_rate,
        total_classes_sponsored=total_classes_sponsored,
        current_user=current_user
    )
