from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify
from flask_login import login_required, current_user
from bson import ObjectId
from models import get_db
from models.group import GroupModel
from models.group_notification import GroupNotification
from models.user import User
from models.teacher import Teacher
from services.group import (
    join_group_logic,
    leave_group_logic,
    schedule_group_logic,
    accept_group_logic,
    reject_group_logic
)

groups_bp = Blueprint("groups", __name__)

@groups_bp.route("/api/groups/create", methods=["GET", "POST"])
@login_required
def create_group():
    if current_user.role != "student":
        flash("Only students can create group classes.", "warning")
        return redirect(url_for("auth.dashboard_redirect"))

    db = get_db()
    if request.method == "POST":
        doubt = request.form.get("doubt", "").strip()
        max_students = int(request.form.get("max_students", 3))
        board = request.form.get("board", "CBSE").strip()
        teacher_id = request.form.get("teacher_id", "").strip()

        if not doubt:
            flash("Please enter details about your doubt/topics.", "danger")
            return redirect(url_for("groups.create_group"))

        if max_students < 2:
            flash("Group classes must have at least 2 students.", "danger")
            return redirect(url_for("groups.create_group"))

        # Create group
        group = GroupModel.create_group(
            doubt=doubt,
            created_by=current_user.id,
            max_students=max_students,
            subject="Math", # restricted to Math only per design decisions
            board=board,
            teacher_id=teacher_id if teacher_id else None
        )

        flash("Group class created successfully! Share the invite link with your peers.", "success")
        return redirect(url_for("groups.view_group", group_id=group.id))

    # GET: fetch verified teachers for optional pre-selection
    teachers_cursor = db.teachers.find({"is_verified": True})
    teachers_list = []
    for t in teachers_cursor:
        t_usr = User.get_by_id(t["user_id"])
        if t_usr:
            teachers_list.append({
                "id": str(t["_id"]),
                "name": t_usr.profile.get("name") or t_usr.username,
                "qualification": t.get("qualification", "Certified Tutor")
            })

    return render_template("student/create_group.html", teachers=teachers_list)

@groups_bp.route("/api/groups/<group_id>", methods=["GET"])
@login_required
def view_group(group_id):
    group = GroupModel.get_by_id(group_id)
    if not group:
        flash("Group not found.", "danger")
        return redirect(url_for("auth.dashboard_redirect"))

    db = get_db()
    creator = User.get_by_id(group.created_by)
    creator_name = creator.profile.get("name") or creator.username if creator else "Student"

    # Fetch group members info
    members = []
    for sid in group.students:
        member_usr = User.get_by_id(sid)
        if member_usr:
            members.append({
                "id": str(member_usr.id),
                "name": member_usr.profile.get("name") or member_usr.username,
                "email": member_usr.email
            })

    # Fetch selected teacher info
    teacher_name = None
    if group.teacher_id:
        teacher = Teacher.get_by_id(group.teacher_id)
        if teacher:
            t_usr = User.get_by_id(teacher.user_id)
            teacher_name = t_usr.profile.get("name") or t_usr.username if t_usr else "Teacher"

    # For creator to schedule: fetch available teachers list
    teachers_list = []
    if str(current_user.id) == group.created_by:
        teachers_cursor = db.teachers.find({"is_verified": True})
        for t in teachers_cursor:
            t_usr = User.get_by_id(t["user_id"])
            if t_usr:
                teachers_list.append({
                    "id": str(t["_id"]),
                    "name": t_usr.profile.get("name") or t_usr.username,
                    "qualification": t.get("qualification", "Certified Tutor")
                })

    # Fetch group notifications for current user relating to this group
    notifications = db.group_notifications.find({
        "group_id": ObjectId(group_id),
        "user_id": ObjectId(current_user.id)
    }).sort("created_at", -1)
    notifications_list = []
    for n in notifications:
        n["id"] = str(n["_id"])
        notifications_list.append(n)

    return render_template(
        "student/group_detail.html",
        group=group,
        creator_name=creator_name,
        members=members,
        teacher_name=teacher_name,
        teachers=teachers_list,
        notifications=notifications_list
    )

@groups_bp.route("/api/groups/<group_id>/join", methods=["POST"])
@login_required
def join_group(group_id):
    if current_user.role != "student":
        flash("Only students can join group classes.", "warning")
        return redirect(url_for("auth.dashboard_redirect"))

    success, message = join_group_logic(group_id, current_user.id)
    if success:
        flash(message, "success")
    else:
        flash(message, "danger")

    return redirect(url_for("groups.view_group", group_id=group_id))

@groups_bp.route("/api/groups/<group_id>/leave", methods=["POST"])
@login_required
def leave_group(group_id):
    if current_user.role != "student":
        return redirect(url_for("auth.dashboard_redirect"))

    success, message = leave_group_logic(group_id, current_user.id)
    if success:
        flash(message, "success")
        return redirect(url_for("groups.my_groups"))
    else:
        flash(message, "danger")
        return redirect(url_for("groups.view_group", group_id=group_id))

@groups_bp.route("/api/groups/<group_id>/schedule", methods=["POST"])
@login_required
def schedule_group(group_id):
    if current_user.role != "student":
        return redirect(url_for("auth.dashboard_redirect"))

    date = request.form.get("date", "").strip()
    time = request.form.get("time", "").strip()
    teacher_id = request.form.get("teacher_id", "").strip()

    if not date or not time or not teacher_id:
        flash("Please enter date, time, and select a teacher.", "danger")
        return redirect(url_for("groups.view_group", group_id=group_id))

    success, message = schedule_group_logic(
        group_id=group_id,
        creator_id=current_user.id,
        date=date,
        time=time,
        teacher_id=teacher_id
    )

    if success:
        flash(message, "success")
    else:
        flash(message, "danger")

    return redirect(url_for("groups.view_group", group_id=group_id))

@groups_bp.route("/api/groups/<group_id>/invite", methods=["GET"])
@login_required
def get_invite(group_id):
    group = GroupModel.get_by_id(group_id)
    if not group:
        flash("Group not found.", "danger")
        return redirect(url_for("auth.dashboard_redirect"))

    invite_url = f"{request.host_url}api/groups/join/{group.invite_link}"
    return render_template("student/group_invite.html", group=group, invite_url=invite_url)

@groups_bp.route("/api/groups/join/<invite_link>", methods=["GET"])
@login_required
def join_by_invite(invite_link):
    if current_user.role != "student":
        flash("Only students can join group classes.", "warning")
        return redirect(url_for("auth.dashboard_redirect"))

    group = GroupModel.get_by_invite_link(invite_link)
    if not group:
        flash("Invalid invite link.", "danger")
        return redirect(url_for("auth.dashboard_redirect"))

    creator = User.get_by_id(group.created_by)
    creator_name = creator.profile.get("name") or creator.username if creator else "Student"

    return render_template("student/join_group.html", group=group, creator_name=creator_name)

@groups_bp.route("/api/groups/my-groups", methods=["GET"])
@login_required
def my_groups():
    if current_user.role != "student":
        return redirect(url_for("auth.dashboard_redirect"))

    db = get_db()
    # Find all groups where student is a member (either created by them or in students list)
    groups_cursor = db.groups.find({
        "students": ObjectId(current_user.id)
    }).sort("created_at", -1)

    my_groups_list = []
    for g in groups_cursor:
        my_groups_list.append(GroupModel(g))

    return render_template("student/groups.html", groups=my_groups_list)

@groups_bp.route("/api/groups/pending", methods=["GET"])
@login_required
def pending_groups():
    if current_user.role not in ["teacher", "admin"]:
        flash("Unauthorized access.", "danger")
        return redirect(url_for("auth.dashboard_redirect"))

    teacher = Teacher.get_by_user_id(current_user.id)
    if not teacher:
        flash("Teacher profile not found.", "danger")
        return redirect(url_for("auth.dashboard_redirect"))

    db = get_db()
    # Find pending/scheduled group classes assigned to this teacher
    groups_cursor = db.groups.find({
        "teacher_id": ObjectId(teacher.id),
        "status": "scheduled"
    }).sort("updated_at", -1)

    pending_list = []
    for g in groups_cursor:
        g_model = GroupModel(g)
        creator = User.get_by_id(g_model.created_by)
        g_model.creator_name = creator.profile.get("name") or creator.username if creator else "Student"
        pending_list.append(g_model)

    return render_template("teacher/pending_groups.html", groups=pending_list)

@groups_bp.route("/api/groups/<group_id>/accept", methods=["POST"])
@login_required
def accept_group(group_id):
    if current_user.role not in ["teacher", "admin"]:
        return redirect(url_for("auth.dashboard_redirect"))

    success, message = accept_group_logic(group_id, current_user.id)
    if success:
        flash(message, "success")
        return redirect(url_for("teacher.dashboard"))
    else:
        flash(message, "danger")
        return redirect(url_for("groups.pending_groups"))

@groups_bp.route("/api/groups/<group_id>/reject", methods=["POST"])
@login_required
def reject_group(group_id):
    if current_user.role not in ["teacher", "admin"]:
        return redirect(url_for("auth.dashboard_redirect"))

    success, message = reject_group_logic(group_id, current_user.id)
    if success:
        flash(message, "success")
    else:
        flash(message, "danger")

    return redirect(url_for("groups.pending_groups"))
