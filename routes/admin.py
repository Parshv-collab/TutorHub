from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from bson import ObjectId
import datetime
from functools import wraps
from models import get_db
from models.user import User
from models.teacher import Teacher
from models.booking import Booking
from models.class_model import ClassModel
from models.transaction import Transaction

admin_bp = Blueprint("admin", __name__)

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != "admin":
            return redirect(url_for("auth.dashboard_redirect"))
        return f(*args, **kwargs)
    return decorated_function

@admin_bp.route("/dashboard")
@login_required
@admin_required
def dashboard():
    db = get_db()

    # Analytics
    revenue_cursor = db.transactions.aggregate([
        {"$match": {"type": "points_purchase", "status": "success"}},
        {"$group": {"_id": None, "total": {"$sum": "$amount"}}}
    ])
    revenue_list = list(revenue_cursor)
    total_revenue = revenue_list[0]["total"] if revenue_list else 0

    total_transactions = db.transactions.count_documents({})
    active_bookings = db.bookings.count_documents({"status": "confirmed"})

    return render_template(
        "admin/dashboard.html",
        total_revenue=total_revenue,
        total_transactions=total_transactions,
        active_bookings=active_bookings
    )

@admin_bp.route("/users")
@login_required
@admin_required
def users():
    db = get_db()
    users_cursor = db.users.find({}).sort("created_at", -1)
    users_list = []
    for u in users_cursor:
        u["id"] = str(u["_id"])
        users_list.append(u)

    return render_template("admin/users.html", users=users_list)

@admin_bp.route("/edit-user/<user_id>", methods=["GET", "POST"])
@login_required
@admin_required
def edit_user(user_id):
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
@admin_required
def transactions():
    db = get_db()
    tx_cursor = db.transactions.find({}).sort("created_at", -1)
    tx_list = []
    for tx in tx_cursor:
        tx["id"] = str(tx["_id"])
        usr = User.get_by_id(tx["user_id"])
        tx["username"] = usr.username if usr else "Unknown"
        tx_list.append(tx)

    return render_template("admin/transactions.html", transactions=tx_list)

@admin_bp.route("/pending-teachers")
@login_required
@admin_required
def pending_teachers():
    db = get_db()
    teachers_cursor = db.teachers.find({"is_verified": False})
    pending_list = []
    for t in teachers_cursor:
        t["id"] = str(t["_id"])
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
@admin_required
def approve_teacher(teacher_id):
    teacher = Teacher.get_by_id(teacher_id)
    if teacher:
        teacher.verify(True)
        flash("Teacher approved successfully!", "success")
    else:
        flash("Teacher not found.", "danger")

    return redirect(url_for("admin.pending_teachers"))

@admin_bp.route("/reject-teacher/<teacher_id>", methods=["POST"])
@login_required
@admin_required
def reject_teacher(teacher_id):
    teacher = Teacher.get_by_id(teacher_id)
    if teacher:
        db = get_db()
        db.teachers.delete_one({"_id": ObjectId(teacher_id)})
        db.users.delete_one({"_id": ObjectId(teacher.user_id)})
        flash("Teacher registration rejected and account deleted.", "info")
    else:
        flash("Teacher not found.", "danger")

    return redirect(url_for("admin.pending_teachers"))

@admin_bp.route("/refund", methods=["GET", "POST"])
@login_required
@admin_required
def refund():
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

        # Refund exact points used by student (no extra fee/bonus as per platform spec)
        refund_points = booking.points_used
        student = User.get_by_id(booking.student_id)
        if student:
            student.update_wallet(refund_points)
            Transaction.create_transaction(
                user_id=student.id,
                type_str="refund",
                points=refund_points,
                amount=0,
                status="success"
            )

        booking.cancel_booking()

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

    bookings_cursor = db.bookings.find({"status": "confirmed"}).sort("created_at", -1)
    bookings_list = []
    for bk in bookings_cursor:
        bk["id"] = str(bk["_id"])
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
@admin_required
def toggle_user_status(user_id):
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
@admin_required
def bookings():
    db = get_db()
    bookings_cursor = db.bookings.find({}).sort("created_at", -1)
    bookings_list = []
    for bk in bookings_cursor:
        bk["id"] = str(bk["_id"])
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
            bk["class_type"] = "1-on-1"
            bk["subject"] = "Math"

        bookings_list.append(bk)

    return render_template("admin/bookings.html", bookings=bookings_list)


# ==========================================
# 1. FULL TEACHER MANAGEMENT
# ==========================================

@admin_bp.route("/teachers")
@login_required
@admin_required
def teachers():
    db = get_db()
    search_q = request.args.get("search", "").strip().lower()
    status_f = request.args.get("status", "all").strip().lower()
    page = int(request.args.get("page", 1))
    limit = 10

    teachers_cursor = db.teachers.find({})
    teachers_list = []
    for t in teachers_cursor:
        teacher_obj = Teacher(t)
        usr = User.get_by_id(teacher_obj.user_id)
        if not usr:
            continue

        # Status filters
        if status_f == "verified" and (not teacher_obj.is_verified or usr.is_disabled):
            continue
        elif status_f == "unverified" and (teacher_obj.is_verified or usr.is_disabled):
            continue
        elif status_f == "disabled" and not usr.is_disabled:
            continue

        # Search matching
        if search_q:
            name = usr.profile.get("name", "").lower()
            username = usr.username.lower()
            email = usr.email.lower()
            qual = teacher_obj.qualification.lower()
            bio = teacher_obj.bio.lower()
            if search_q not in name and search_q not in username and search_q not in email and search_q not in qual and search_q not in bio:
                continue

        t_data = {
            "id": teacher_obj.id,
            "username": usr.username,
            "email": usr.email,
            "name": usr.profile.get("name") or usr.username,
            "phone": usr.profile.get("phone") or "N/A",
            "qualification": teacher_obj.qualification,
            "hourly_rate": teacher_obj.hourly_rate,
            "is_verified": teacher_obj.is_verified,
            "is_disabled": usr.is_disabled,
            "earnings": teacher_obj.earnings
        }
        teachers_list.append(t_data)

    total = len(teachers_list)
    start_idx = (page - 1) * limit
    end_idx = start_idx + limit
    paginated_teachers = teachers_list[start_idx:end_idx]

    total_pages = (total + limit - 1) // limit

    return render_template(
        "admin/teachers.html",
        teachers=paginated_teachers,
        search=search_q,
        status=status_f,
        page=page,
        total_pages=total_pages
    )

@admin_bp.route("/teachers/<teacher_id>")
@login_required
@admin_required
def teacher_detail(teacher_id):
    db = get_db()
    teacher_data = db.teachers.find_one({"_id": ObjectId(teacher_id)})
    if not teacher_data:
        flash("Teacher not found.", "danger")
        return redirect(url_for("admin.teachers"))

    teacher = Teacher(teacher_data)
    usr = User.get_by_id(teacher.user_id)
    if not usr:
        flash("Teacher's user account not found.", "danger")
        return redirect(url_for("admin.teachers"))

    classes_cursor = db.classes.find({"teacher_id": ObjectId(teacher_id)}).sort("date", -1)
    classes_list = []
    for c in classes_cursor:
        c["id"] = str(c["_id"])
        classes_list.append(c)

    bookings_cursor = db.bookings.find({"teacher_id": ObjectId(teacher_id)})
    students_dict = {}
    for bk in bookings_cursor:
        stud_id = str(bk["student_id"])
        if stud_id not in students_dict:
            student_user = User.get_by_id(bk["student_id"])
            if student_user:
                students_dict[stud_id] = {
                    "name": student_user.profile.get("name") or student_user.username,
                    "email": student_user.email,
                    "phone": student_user.profile.get("phone") or "N/A",
                    "bookings_count": 0,
                    "total_spent": 0
                }
        if stud_id in students_dict:
            students_dict[stud_id]["bookings_count"] += 1
            students_dict[stud_id]["total_spent"] += bk.get("points_used", 0)

    students_list = list(students_dict.values())

    return render_template(
        "admin/teacher_detail.html",
        teacher=teacher,
        target_user=usr,
        classes=classes_list,
        students=students_list
    )

@admin_bp.route("/teachers/<teacher_id>/edit", methods=["GET", "POST"])
@login_required
@admin_required
def edit_teacher(teacher_id):
    db = get_db()
    teacher_data = db.teachers.find_one({"_id": ObjectId(teacher_id)})
    if not teacher_data:
        flash("Teacher not found.", "danger")
        return redirect(url_for("admin.teachers"))

    teacher = Teacher(teacher_data)
    usr = User.get_by_id(teacher.user_id)

    if request.method == "POST":
        qualification = request.form.get("qualification", "").strip()
        bio = request.form.get("bio", "").strip()
        hourly_rate = int(request.form.get("hourly_rate", 10))

        db.teachers.update_one(
            {"_id": ObjectId(teacher_id)},
            {"$set": {
                "qualification": qualification,
                "bio": bio,
                "hourly_rate": hourly_rate
            }}
        )
        flash("Teacher details updated successfully.", "success")
        return redirect(url_for("admin.teacher_detail", teacher_id=teacher_id))

    return render_template("admin/edit_teacher.html", teacher=teacher, target_user=usr)

@admin_bp.route("/teachers/<teacher_id>/toggle", methods=["POST"])
@login_required
@admin_required
def toggle_teacher(teacher_id):
    db = get_db()
    teacher_data = db.teachers.find_one({"_id": ObjectId(teacher_id)})
    if not teacher_data:
        flash("Teacher not found.", "danger")
        return redirect(url_for("admin.teachers"))

    teacher = Teacher(teacher_data)
    usr = User.get_by_id(teacher.user_id)
    if usr:
        if str(current_user.id) == str(usr.id):
            flash("You cannot restrict or disable your own administrator account.", "danger")
            return redirect(url_for("admin.teachers"))

        current_status = usr.is_disabled
        new_status = not current_status
        db.users.update_one({"_id": ObjectId(usr.id)}, {"$set": {"is_disabled": new_status}})
        status_str = "restricted" if new_status else "restored"
        flash(f"Teacher account '{usr.username}' has been successfully {status_str}.", "success")
    else:
        flash("Associated user account not found.", "danger")

    return redirect(url_for("admin.teachers"))


# ==========================================
# 2. CLASS MANAGEMENT
# ==========================================

@admin_bp.route("/classes")
@login_required
@admin_required
def classes():
    db = get_db()
    status_f = request.args.get("status", "all").strip().lower()
    search_q = request.args.get("search", "").strip().lower()
    page = int(request.args.get("page", 1))
    limit = 10

    classes_cursor = db.classes.find({})
    classes_list = []
    for c in classes_cursor:
        class_obj = ClassModel(c)
        teacher = Teacher.get_by_id(class_obj.teacher_id)
        teacher_usr = User.get_by_id(teacher.user_id) if teacher else None

        # Status Filter
        if status_f != "all" and class_obj.status != status_f:
            continue

        # Search Filter
        if search_q:
            t_name = teacher_usr.profile.get("name", "").lower() if teacher_usr else ""
            t_username = teacher_usr.username.lower() if teacher_usr else ""
            subject = class_obj.subject.lower()
            query = class_obj.query.lower()
            if search_q not in t_name and search_q not in t_username and search_q not in subject and search_q not in query:
                continue

        c_data = {
            "id": class_obj.id,
            "teacher_name": teacher_usr.profile.get("name") or teacher_usr.username if teacher_usr else "Unknown",
            "subject": class_obj.subject,
            "date": class_obj.date,
            "time": class_obj.time,
            "class_type": class_obj.class_type,
            "points_required": class_obj.points_required,
            "max_students": class_obj.max_students,
            "current_students": class_obj.current_students,
            "status": class_obj.status
        }
        classes_list.append(c_data)

    classes_list.sort(key=lambda x: (x["date"], x["time"]), reverse=True)

    total = len(classes_list)
    start_idx = (page - 1) * limit
    end_idx = start_idx + limit
    paginated_classes = classes_list[start_idx:end_idx]

    total_pages = (total + limit - 1) // limit

    return render_template(
        "admin/classes.html",
        classes=paginated_classes,
        status=status_f,
        search=search_q,
        page=page,
        total_pages=total_pages
    )

@admin_bp.route("/classes/<class_id>")
@login_required
@admin_required
def class_detail(class_id):
    db = get_db()
    class_data = db.classes.find_one({"_id": ObjectId(class_id)})
    if not class_data:
        flash("Class not found.", "danger")
        return redirect(url_for("admin.classes"))

    class_obj = ClassModel(class_data)
    teacher = Teacher.get_by_id(class_obj.teacher_id)
    teacher_usr = User.get_by_id(teacher.user_id) if teacher else None

    bookings_cursor = db.bookings.find({"class_id": ObjectId(class_id)})
    bookings_list = []
    for bk in bookings_cursor:
        bk["id"] = str(bk["_id"])
        usr = User.get_by_id(bk["student_id"])
        bk["student_name"] = usr.profile.get("name") or usr.username if usr else "Unknown"
        bk["student_email"] = usr.email if usr else ""
        bk["student_phone"] = usr.profile.get("phone") or "N/A" if usr else "N/A"
        bookings_list.append(bk)

    return render_template(
        "admin/class_detail.html",
        cls=class_obj,
        teacher_usr=teacher_usr,
        bookings=bookings_list
    )

@admin_bp.route("/classes/<class_id>/cancel", methods=["POST"])
@login_required
@admin_required
def cancel_class(class_id):
    db = get_db()
    class_data = db.classes.find_one({"_id": ObjectId(class_id)})
    if not class_data:
        flash("Class not found.", "danger")
        return redirect(url_for("admin.classes"))

    class_obj = ClassModel(class_data)
    if class_obj.status == "cancelled":
        flash("Class is already cancelled.", "warning")
        return redirect(url_for("admin.classes"))

    # Refund all active bookings
    bookings_cursor = db.bookings.find({"class_id": ObjectId(class_id), "status": "confirmed"})
    refund_count = 0
    for bk_data in bookings_cursor:
        bk = Booking(bk_data)
        refund_points = bk.points_used
        student = User.get_by_id(bk.student_id)
        if student:
            student.update_wallet(refund_points)
            Transaction.create_transaction(
                user_id=student.id,
                type_str="refund",
                points=refund_points,
                amount=0,
                status="success"
            )
        bk.cancel_booking()
        refund_count += 1

    # Mark class as cancelled
    class_obj.mark_cancelled()
    db.classes.update_one(
        {"_id": ObjectId(class_id)},
        {"$set": {"current_students": 0}}
    )

    flash(f"Class successfully cancelled. {refund_count} booking(s) refunded.", "success")
    return redirect(url_for("admin.classes"))

@admin_bp.route("/classes/<class_id>/delete", methods=["POST"])
@login_required
@admin_required
def delete_class(class_id):
    db = get_db()
    res = db.classes.delete_one({"_id": ObjectId(class_id)})
    if res.deleted_count > 0:
        db.bookings.update_many(
            {"class_id": ObjectId(class_id)},
            {"$set": {"status": "cancelled"}}
        )
        flash("Class permanently deleted from system.", "success")
    else:
        flash("Class not found.", "danger")

    return redirect(url_for("admin.classes"))


# ==========================================
# 3. REVENUE ANALYTICS
# ==========================================

@admin_bp.route("/analytics")
@login_required
@admin_required
def analytics():
    db = get_db()

    # 1. Total revenue & monthly trend using successful points_purchase transactions
    revenue_cursor = db.transactions.find({"type": "points_purchase", "status": "success"})
    total_revenue = 0
    monthly_trend = {}

    for tx in revenue_cursor:
        amt = tx.get("amount", 0)
        total_revenue += amt

        created_at = tx.get("created_at")
        if isinstance(created_at, datetime.datetime):
            month_str = created_at.strftime("%B %Y")
            month_key = created_at.strftime("%Y-%m")
        else:
            month_str = "Unknown Month"
            month_key = "0000-00"

        if month_key not in monthly_trend:
            monthly_trend[month_key] = {"month": month_str, "amount": 0}
        monthly_trend[month_key]["amount"] += amt

    sorted_months = sorted(monthly_trend.keys())
    trend_list = [monthly_trend[k] for k in sorted_months]

    # 2. Revenue by teacher (top earners)
    teachers_cursor = db.teachers.find({}).sort("earnings.total_points", -1)
    top_earners = []
    for t in teachers_cursor:
        usr = User.get_by_id(t["user_id"])
        if usr:
            top_earners.append({
                "name": usr.profile.get("name") or usr.username,
                "username": usr.username,
                "qualification": t.get("qualification", "Certified Tutor"),
                "total_points": t.get("earnings", {}).get("total_points", 0),
                "total_sessions": t.get("earnings", {}).get("total_sessions", 0)
            })

    # 3. Total points in circulation
    points_circulation_cursor = db.users.aggregate([
        {"$group": {"_id": None, "total_points": {"$sum": "$wallet.points"}}}
    ])
    points_list = list(points_circulation_cursor)
    points_in_circulation = points_list[0]["total_points"] if points_list else 0

    # 4. Pending/unsettled transactions
    pending_tx_count = db.transactions.count_documents({"status": "pending"})
    pending_tx_cursor = db.transactions.aggregate([
        {"$match": {"status": "pending"}},
        {"$group": {"_id": None, "total_pending_amount": {"$sum": "$amount"}}}
    ])
    pending_list = list(pending_tx_cursor)
    pending_amount = pending_list[0]["total_pending_amount"] if pending_list else 0

    return render_template(
        "admin/analytics.html",
        total_revenue=total_revenue,
        trend=trend_list,
        top_earners=top_earners,
        points_in_circulation=points_in_circulation,
        pending_tx_count=pending_tx_count,
        pending_amount=pending_amount
    )


# ==========================================
# 4. ANNOUNCEMENTS / NOTIFICATIONS
# ==========================================

@admin_bp.route("/announcements")
@login_required
@admin_required
def announcements():
    from models.notification import Notification
    past_announcements = Notification.get_all_announcements()
    return render_template("admin/announcements.html", announcements=past_announcements)

@admin_bp.route("/announcements/send", methods=["GET", "POST"])
@login_required
@admin_required
def send_announcement():
    from models.notification import Notification
    if request.method == "POST":
        target_role = request.form.get("target_role", "all").strip().lower()
        title = request.form.get("title", "").strip()
        message = request.form.get("message", "").strip()

        if not title or not message:
            flash("Title and message are required.", "danger")
            return redirect(url_for("admin.announcements"))

        Notification.create_announcement(target_role, title, message)
        flash("Announcement broadcasted successfully!", "success")
        return redirect(url_for("admin.announcements"))

    return redirect(url_for("admin.announcements"))


# ==========================================
# 5. SYSTEM SETTINGS
# ==========================================

@admin_bp.route("/groups")
@login_required
@admin_required
def groups():
    db = get_db()
    groups_cursor = db.groups.find({}).sort("created_at", -1)
    groups_list = []
    for g in groups_cursor:
        from models.group import GroupModel
        g_model = GroupModel(g)
        creator = User.get_by_id(g_model.created_by)
        g_model.creator_name = creator.profile.get("name") or creator.username if creator else "Student"

        # Teacher info if assigned
        g_model.teacher_name = "Unassigned"
        if g_model.teacher_id:
            teacher = Teacher.get_by_id(g_model.teacher_id)
            if teacher:
                t_usr = User.get_by_id(teacher.user_id)
                g_model.teacher_name = t_usr.profile.get("name") or t_usr.username if t_usr else "Teacher"

        groups_list.append(g_model)
    return render_template("admin/groups.html", groups=groups_list)

@admin_bp.route("/groups/<group_id>/cancel", methods=["POST"])
@login_required
@admin_required
def cancel_group(group_id):
    db = get_db()
    db.groups.update_one(
        {"_id": ObjectId(group_id)},
        {"$set": {
            "status": "cancelled",
            "updated_at": datetime.datetime.now(datetime.timezone.utc)
        }}
    )

    # Notify all members of cancellation
    from models.group import GroupModel
    group = GroupModel.get_by_id(group_id)
    if group:
        from models.group_notification import GroupNotification
        for sid in group.students:
            GroupNotification.create_notification(
                group_id=group.id,
                user_id=sid,
                type_str="teacher_rejected",
                message="Your group study class has been cancelled by an administrator."
            )

    flash("Group class was successfully cancelled by administrator.", "success")
    return redirect(url_for("admin.groups"))

@admin_bp.route("/settings", methods=["GET", "POST"])
@login_required
@admin_required
def settings():
    from config import Config
    db = get_db()

    if request.method == "POST":
        points_per_rupee = int(request.form.get("points_per_rupee", 1))
        one_on_one_cost = int(request.form.get("one_on_one_cost", 10))
        group_cost = int(request.form.get("group_cost", 5))

        enable_test_bookings = request.form.get("enable_test_bookings") == "true"
        enable_direct_razorpay = request.form.get("enable_direct_razorpay") == "true"
        enable_ngo_portal = request.form.get("enable_ngo_portal") == "true"

        site_name = request.form.get("site_name", "TutorHub").strip()
        site_logo = request.form.get("site_logo", "📚").strip()
        site_tagline = request.form.get("site_tagline", "").strip()

        # Update in DB
        db.settings.update_one(
            {"_id": "system_settings"},
            {"$set": {
                "POINTS_PER_RUPEE": points_per_rupee,
                "ONE_ON_ONE_COST": one_on_one_cost,
                "GROUP_COST": group_cost,
                "ENABLE_TEST_BOOKINGS": enable_test_bookings,
                "ENABLE_DIRECT_RAZORPAY": enable_direct_razorpay,
                "ENABLE_NGO_PORTAL": enable_ngo_portal,
                "SITE_NAME": site_name,
                "SITE_LOGO": site_logo,
                "SITE_TAGLINE": site_tagline
            }},
            upsert=True
        )

        # Force live Config reload
        Config.load_from_db()

        flash("System settings updated successfully and reloaded live!", "success")
        return redirect(url_for("admin.settings"))

    return render_template("admin/settings.html", config=Config)
