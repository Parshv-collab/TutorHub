from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from bson import ObjectId
import datetime
import math
from models import get_db
from models.user import User
from models.teacher import Teacher
from models.booking import Booking
from models.class_model import ClassModel
from models.transaction import Transaction
from models.notification import Notification
from models.settings import SystemSettings
from utils.decorators import admin_required

admin_bp = Blueprint("admin", __name__)

# Items per page for the new paginated admin list views
PER_PAGE = 15


def _paginate(items, page, per_page=PER_PAGE):
    """Simple in-memory pagination helper for admin list views."""
    total = len(items)
    total_pages = max(1, math.ceil(total / per_page))
    try:
        page = int(page)
    except (TypeError, ValueError):
        page = 1
    page = max(1, min(page, total_pages))
    start = (page - 1) * per_page
    end = start + per_page
    return items[start:end], page, total_pages, total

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


# ======================================================================
# 1. FULL TEACHER MANAGEMENT
# ======================================================================

@admin_bp.route("/teachers")
@login_required
@admin_required
def teachers():
    db = get_db()
    search_q = request.args.get("q", "").strip().lower()
    status_filter = request.args.get("status", "all")
    page = request.args.get("page", 1)

    teachers_cursor = db.teachers.find({}).sort("created_at", -1)
    teachers_list = []
    for t in teachers_cursor:
        t["id"] = str(t["_id"])
        usr = User.get_by_id(t["user_id"])
        if usr:
            t["username"] = usr.username
            t["email"] = usr.email
            t["name"] = usr.profile.get("name", "")
            t["is_disabled"] = usr.is_disabled
            t["wallet_points"] = usr.wallet.get("points", 0)
        else:
            t["username"] = "unknown"
            t["email"] = ""
            t["name"] = "Unknown"
            t["is_disabled"] = False
            t["wallet_points"] = 0
        teachers_list.append(t)

    # Status filter: verified / pending / disabled / active
    if status_filter == "verified":
        teachers_list = [t for t in teachers_list if t.get("is_verified")]
    elif status_filter == "pending":
        teachers_list = [t for t in teachers_list if not t.get("is_verified")]
    elif status_filter == "disabled":
        teachers_list = [t for t in teachers_list if t.get("is_disabled")]
    elif status_filter == "active":
        teachers_list = [t for t in teachers_list if not t.get("is_disabled")]

    # Search across username, email, name, and subjects
    if search_q:
        def matches(t):
            haystack = " ".join([
                t.get("username", ""),
                t.get("email", ""),
                t.get("name", ""),
                " ".join(t.get("subjects", [])),
            ]).lower()
            return search_q in haystack
        teachers_list = [t for t in teachers_list if matches(t)]

    page_items, page, total_pages, total = _paginate(teachers_list, page)

    return render_template(
        "admin/teachers.html",
        teachers=page_items,
        search_q=search_q,
        status_filter=status_filter,
        page=page,
        total_pages=total_pages,
        total=total,
    )


@admin_bp.route("/teachers/<teacher_id>")
@login_required
@admin_required
def teacher_detail(teacher_id):
    db = get_db()
    teacher = Teacher.get_by_id(teacher_id)
    if not teacher:
        flash("Teacher not found.", "danger")
        return redirect(url_for("admin.teachers"))

    target_user = User.get_by_id(teacher.user_id)

    classes_cursor = db.classes.find({"teacher_id": ObjectId(teacher.id)}).sort("created_at", -1)
    classes_list = []
    for c in classes_cursor:
        c["id"] = str(c["_id"])
        classes_list.append(c)

    bookings_cursor = db.bookings.find({"teacher_id": ObjectId(teacher.id)}).sort("created_at", -1)
    bookings_list = []
    for bk in bookings_cursor:
        bk["id"] = str(bk["_id"])
        student = User.get_by_id(bk["student_id"])
        bk["student_name"] = student.profile.get("name", student.username) if student else "Unknown"
        bk["student_email"] = student.email if student else ""
        bookings_list.append(bk)

    return render_template(
        "admin/teacher_detail.html",
        teacher=teacher,
        target_user=target_user,
        classes=classes_list,
        bookings=bookings_list,
        edit_mode=False,
    )


@admin_bp.route("/teachers/<teacher_id>/edit", methods=["GET", "POST"])
@login_required
@admin_required
def edit_teacher(teacher_id):
    db = get_db()
    teacher = Teacher.get_by_id(teacher_id)
    if not teacher:
        flash("Teacher not found.", "danger")
        return redirect(url_for("admin.teachers"))

    target_user = User.get_by_id(teacher.user_id)

    if request.method == "POST":
        qualification = request.form.get("qualification", "").strip() or teacher.qualification
        bio = request.form.get("bio", "").strip() or teacher.bio
        subjects_raw = request.form.get("subjects", "")
        subjects = [s.strip() for s in subjects_raw.split(",") if s.strip()] or teacher.subjects

        try:
            hourly_rate = int(request.form.get("hourly_rate", teacher.hourly_rate))
            if hourly_rate < 0:
                raise ValueError
        except (ValueError, TypeError):
            flash("Hourly rate must be a valid non-negative number.", "danger")
            return redirect(url_for("admin.edit_teacher", teacher_id=teacher_id))

        db.teachers.update_one(
            {"_id": ObjectId(teacher.id)},
            {"$set": {
                "qualification": qualification,
                "bio": bio,
                "subjects": subjects,
                "hourly_rate": hourly_rate,
            }}
        )
        flash(f"Teacher profile for '{target_user.username if target_user else teacher.id}' updated successfully.", "success")
        return redirect(url_for("admin.teacher_detail", teacher_id=teacher_id))

    return render_template(
        "admin/teacher_detail.html",
        teacher=teacher,
        target_user=target_user,
        classes=[],
        bookings=[],
        edit_mode=True,
    )


@admin_bp.route("/teachers/<teacher_id>/toggle", methods=["POST"])
@login_required
@admin_required
def toggle_teacher(teacher_id):
    db = get_db()
    teacher = Teacher.get_by_id(teacher_id)
    if not teacher:
        flash("Teacher not found.", "danger")
        return redirect(url_for("admin.teachers"))

    target_user = User.get_by_id(teacher.user_id)
    if not target_user:
        flash("Linked user account for this teacher could not be found.", "danger")
        return redirect(url_for("admin.teachers"))

    if str(current_user.id) == str(target_user.id):
        flash("You cannot disable your own administrator account.", "danger")
        return redirect(url_for("admin.teachers"))

    new_status = not target_user.is_disabled
    db.users.update_one({"_id": ObjectId(target_user.id)}, {"$set": {"is_disabled": new_status}})
    status_str = "disabled" if new_status else "re-enabled"
    flash(f"Teacher account '{target_user.username}' has been {status_str}.", "success")

    return redirect(request.referrer or url_for("admin.teachers"))


# ======================================================================
# 2. CLASS MANAGEMENT
# ======================================================================

@admin_bp.route("/classes")
@login_required
@admin_required
def classes():
    db = get_db()
    search_q = request.args.get("q", "").strip().lower()
    status_filter = request.args.get("status", "all")
    page = request.args.get("page", 1)

    classes_cursor = db.classes.find({}).sort("created_at", -1)
    classes_list = []
    for c in classes_cursor:
        c["id"] = str(c["_id"])
        teacher = Teacher.get_by_id(c["teacher_id"])
        if teacher:
            t_user = User.get_by_id(teacher.user_id)
            c["teacher_name"] = t_user.profile.get("name", t_user.username) if t_user else "Unknown"
        else:
            c["teacher_name"] = "Unknown"
        classes_list.append(c)

    if status_filter != "all":
        classes_list = [c for c in classes_list if c.get("status") == status_filter]

    if search_q:
        def matches(c):
            haystack = " ".join([
                c.get("subject", ""),
                c.get("teacher_name", ""),
                c.get("board", ""),
                c.get("class_type", ""),
            ]).lower()
            return search_q in haystack
        classes_list = [c for c in classes_list if matches(c)]

    page_items, page, total_pages, total = _paginate(classes_list, page)

    return render_template(
        "admin/classes.html",
        classes=page_items,
        search_q=search_q,
        status_filter=status_filter,
        page=page,
        total_pages=total_pages,
        total=total,
    )


@admin_bp.route("/classes/<class_id>")
@login_required
@admin_required
def class_detail(class_id):
    db = get_db()
    cls = ClassModel.get_by_id(class_id)
    if not cls:
        flash("Class not found.", "danger")
        return redirect(url_for("admin.classes"))

    teacher = Teacher.get_by_id(cls.teacher_id)
    teacher_user = User.get_by_id(teacher.user_id) if teacher else None

    bookings_cursor = db.bookings.find({"class_id": ObjectId(cls.id)}).sort("created_at", -1)
    bookings_list = []
    for bk in bookings_cursor:
        bk["id"] = str(bk["_id"])
        student = User.get_by_id(bk["student_id"])
        bk["student_name"] = student.profile.get("name", student.username) if student else "Unknown"
        bk["student_email"] = student.email if student else ""
        bookings_list.append(bk)

    return render_template(
        "admin/class_detail.html",
        cls=cls,
        teacher=teacher,
        teacher_user=teacher_user,
        bookings=bookings_list,
    )


@admin_bp.route("/classes/<class_id>/cancel", methods=["POST"])
@login_required
@admin_required
def cancel_class(class_id):
    db = get_db()
    cls = ClassModel.get_by_id(class_id)
    if not cls:
        flash("Class not found.", "danger")
        return redirect(url_for("admin.classes"))

    reason = request.form.get("reason", "").strip()
    if not reason:
        flash("Please provide a reason for cancelling this class.", "danger")
        return redirect(url_for("admin.class_detail", class_id=class_id))

    if cls.status == "cancelled":
        flash("This class is already cancelled.", "warning")
        return redirect(url_for("admin.class_detail", class_id=class_id))

    # Fully refund any students with a confirmed booking on this class
    bookings_cursor = db.bookings.find({"class_id": ObjectId(cls.id), "status": "confirmed"})
    refunded_count = 0
    for bk in bookings_cursor:
        student = User.get_by_id(bk["student_id"])
        if student:
            student.update_wallet(bk.get("points_used", 0))
            Transaction.create_transaction(
                user_id=student.id,
                type_str="refund",
                points=bk.get("points_used", 0),
                amount=0,
                status="success",
            )
        db.bookings.update_one({"_id": bk["_id"]}, {"$set": {"status": "cancelled"}})
        refunded_count += 1

    cls.mark_cancelled(reason=reason)
    db.classes.update_one({"_id": ObjectId(cls.id)}, {"$set": {"current_students": 0}})

    flash(f"Class cancelled successfully. {refunded_count} student(s) were refunded in full.", "success")
    return redirect(url_for("admin.class_detail", class_id=class_id))


@admin_bp.route("/classes/<class_id>/delete", methods=["POST"])
@login_required
@admin_required
def delete_class(class_id):
    db = get_db()
    cls = ClassModel.get_by_id(class_id)
    if not cls:
        flash("Class not found.", "danger")
        return redirect(url_for("admin.classes"))

    active_bookings = db.bookings.count_documents({"class_id": ObjectId(cls.id), "status": "confirmed"})
    if active_bookings > 0:
        flash("This class still has active student bookings. Cancel it first so students are refunded, then delete.", "danger")
        return redirect(url_for("admin.class_detail", class_id=class_id))

    db.classes.delete_one({"_id": ObjectId(cls.id)})
    flash("Class permanently deleted.", "success")
    return redirect(url_for("admin.classes"))


# ======================================================================
# 3. REVENUE ANALYTICS
# ======================================================================

@admin_bp.route("/analytics")
@login_required
@admin_required
def analytics():
    db = get_db()

    # Total revenue from successful point purchases
    revenue_cursor = db.transactions.aggregate([
        {"$match": {"type": "points_purchase", "status": "success"}},
        {"$group": {"_id": None, "total": {"$sum": "$amount"}}},
    ])
    revenue_list = list(revenue_cursor)
    total_revenue = revenue_list[0]["total"] if revenue_list else 0

    # Revenue by teacher (top earners by points earned)
    teachers_cursor = db.teachers.find({}).sort("earnings.total_points", -1).limit(10)
    top_earners = []
    for t in teachers_cursor:
        usr = User.get_by_id(t["user_id"])
        earnings = t.get("earnings", {"total_points": 0, "total_sessions": 0})
        top_earners.append({
            "name": usr.profile.get("name", usr.username) if usr else "Unknown",
            "username": usr.username if usr else "unknown",
            "total_points": earnings.get("total_points", 0),
            "total_sessions": earnings.get("total_sessions", 0),
        })

    # Monthly revenue trend (last 6 months with activity)
    monthly_totals = {}
    tx_cursor = db.transactions.find({"type": "points_purchase", "status": "success"})
    for tx in tx_cursor:
        created = tx.get("created_at")
        if not created:
            continue
        key = created.strftime("%Y-%m")
        monthly_totals[key] = monthly_totals.get(key, 0) + tx.get("amount", 0)

    sorted_months = sorted(monthly_totals.keys())[-6:]
    monthly_trend = [{"month": m, "total": monthly_totals[m]} for m in sorted_months]
    max_monthly_total = max([m["total"] for m in monthly_trend], default=0)

    # Total points currently in circulation across all wallets
    points_cursor = db.users.aggregate([
        {"$group": {"_id": None, "total": {"$sum": "$wallet.points"}}}
    ])
    points_list = list(points_cursor)
    total_points_circulation = points_list[0]["total"] if points_list else 0

    # Pending / unsettled transactions
    pending_cursor = db.transactions.find({"status": {"$in": ["pending", "failed"]}}).sort("created_at", -1).limit(25)
    pending_list = []
    for tx in pending_cursor:
        tx["id"] = str(tx["_id"])
        usr = User.get_by_id(tx["user_id"])
        tx["username"] = usr.username if usr else "Unknown"
        pending_list.append(tx)

    return render_template(
        "admin/analytics.html",
        total_revenue=total_revenue,
        top_earners=top_earners,
        monthly_trend=monthly_trend,
        max_monthly_total=max_monthly_total,
        total_points_circulation=total_points_circulation,
        pending_transactions=pending_list,
    )


# ======================================================================
# 4. ANNOUNCEMENTS / NOTIFICATIONS
# ======================================================================

@admin_bp.route("/announcements")
@login_required
@admin_required
def announcements():
    return render_template("admin/announcements.html", notifications=Notification.get_all())


@admin_bp.route("/announcements/send", methods=["GET", "POST"])
@login_required
@admin_required
def send_announcement():
    if request.method == "GET":
        return redirect(url_for("admin.announcements") + "#send-form")

    title = request.form.get("title", "").strip()
    message = request.form.get("message", "").strip()
    audience = request.form.get("audience", "all").strip()

    if not title or not message:
        flash("Both a title and a message are required to send an announcement.", "danger")
        return redirect(url_for("admin.announcements") + "#send-form")

    sender_name = current_user.profile.get("name") or current_user.username

    notif = Notification.create_notification(
        title=title,
        message=message,
        audience=audience,
        sent_by=current_user.id,
        sent_by_name=sender_name,
    )
    flash(f"Announcement sent to {notif.recipient_count} recipient(s).", "success")
    return redirect(url_for("admin.announcements"))


# ======================================================================
# 5. SYSTEM SETTINGS
# ======================================================================

@admin_bp.route("/settings", methods=["GET", "POST"])
@login_required
@admin_required
def settings():
    if request.method == "POST":
        try:
            points_per_rupee = int(request.form.get("points_per_rupee", 1))
            one_on_one_cost = int(request.form.get("one_on_one_cost", 10))
            group_cost = int(request.form.get("group_cost", 5))
            if points_per_rupee <= 0 or one_on_one_cost < 0 or group_cost < 0:
                raise ValueError
        except (ValueError, TypeError):
            flash("Pricing values must be valid numbers, and the point rate must be greater than zero.", "danger")
            return redirect(url_for("admin.settings"))

        site_name = request.form.get("site_name", "").strip() or "TutorHub"
        site_tagline = request.form.get("site_tagline", "").strip()
        site_logo = request.form.get("site_logo", "").strip() or "📚"

        SystemSettings.update_settings(
            points_per_rupee=points_per_rupee,
            one_on_one_cost=one_on_one_cost,
            group_cost=group_cost,
            enable_test_bookings="enable_test_bookings" in request.form,
            enable_ngo_portal="enable_ngo_portal" in request.form,
            enable_direct_razorpay="enable_direct_razorpay" in request.form,
            site_name=site_name,
            site_tagline=site_tagline,
            site_logo=site_logo,
        )
        flash("System settings updated successfully.", "success")
        return redirect(url_for("admin.settings"))

    current_settings = SystemSettings.get_settings()
    return render_template("admin/settings.html", settings=current_settings)
