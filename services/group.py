from bson import ObjectId
from models import get_db
from models.group import GroupModel
from models.group_notification import GroupNotification
from models.user import User
from models.class_model import ClassModel
from models.booking import Booking
from models.transaction import Transaction
from models.teacher import Teacher
import datetime

def calculate_price_per_student(max_students):
    from config import Config
    total_price = Config.GROUP_COST
    return round(total_price / max_students, 1)

def join_group_logic(group_id, student_id):
    group = GroupModel.get_by_id(group_id)
    if not group:
        return False, "Group not found."

    if group.status not in ["open"]:
        return False, f"Cannot join group. Group status is '{group.status}'."

    if student_id in group.students:
        return False, "You are already a member of this group."

    student_user = User.get_by_id(student_id)
    if not student_user:
        return False, "Student user not found."

    # Add student to group
    success = group.add_student(student_id)
    if not success:
        return False, "Failed to join group."

    # Send notifications to existing members
    student_name = student_user.profile.get("name") or student_user.username
    for sid in group.students:
        if sid != student_id:
            GroupNotification.create_notification(
                group_id=group.id,
                user_id=sid,
                type_str="join",
                message=f"{student_name} has joined your group!"
            )

    # If full, notify creator and selected teacher (if any)
    if group.status == "full":
        GroupNotification.create_notification(
            group_id=group.id,
            user_id=group.created_by,
            type_str="full",
            message=f"Your group is now full! You can schedule the class now."
        )
        if group.teacher_id:
            teacher = Teacher.get_by_id(group.teacher_id)
            if teacher:
                GroupNotification.create_notification(
                    group_id=group.id,
                    user_id=teacher.user_id,
                    type_str="full",
                    message="A group class has been filled and is ready to be scheduled/accepted."
                )

    return True, "Successfully joined the group!"

def leave_group_logic(group_id, student_id):
    group = GroupModel.get_by_id(group_id)
    if not group:
        return False, "Group not found."

    if group.status not in ["open", "full"]:
        return False, "Cannot leave group at this stage."

    if student_id not in group.students:
        return False, "You are not a member of this group."

    if student_id == group.created_by:
        return False, "The group creator cannot leave the group. You can cancel or delete the group instead."

    student_user = User.get_by_id(student_id)
    if not student_user:
        return False, "Student user not found."

    # Remove student
    success = group.remove_student(student_id)
    if not success:
        return False, "Failed to leave group."

    # Send notifications to remaining members
    student_name = student_user.profile.get("name") or student_user.username
    for sid in group.students:
        GroupNotification.create_notification(
            group_id=group.id,
            user_id=sid,
            type_str="leave",
            message=f"{student_name} has left your group."
        )

    return True, "Successfully left the group!"

def schedule_group_logic(group_id, creator_id, date, time, teacher_id):
    group = GroupModel.get_by_id(group_id)
    if not group:
        return False, "Group not found."

    if group.created_by != creator_id:
        return False, "Only the group creator can schedule the class."

    if group.status not in ["full", "open"]:
        # Allow scheduling even if not full if creator wants to, or strictly "full"
        # Let's support "full" or "open" but the prompt says: "When the group is full, the group creator can schedule the class"
        # Let's enforce "full" to be safe. Let's make it strict or allow "full" only.
        if group.status != "full":
            return False, "Group must be full before scheduling the class."

    teacher = Teacher.get_by_id(teacher_id)
    if not teacher:
        return False, "Selected teacher not found."

    group.schedule_group(date, time, teacher_id)

    # Notify teacher
    GroupNotification.create_notification(
        group_id=group.id,
        user_id=teacher.user_id,
        type_str="scheduled",
        message="You have a new pending group class request to accept or reject."
    )

    return True, "Group class scheduled successfully! Awaiting teacher approval."

def accept_group_logic(group_id, teacher_user_id):
    group = GroupModel.get_by_id(group_id)
    if not group:
        return False, "Group not found."

    teacher = Teacher.get_by_user_id(teacher_user_id)
    if not teacher or group.teacher_id != teacher.id:
        return False, "Unauthorized: You are not the assigned teacher for this group."

    if group.status != "scheduled":
        return False, f"Cannot accept. Group status is '{group.status}'."

    # Deduct points from each student and check balance
    db = get_db()
    insufficient_students = []
    student_users = []

    # First, verify all students can pay
    for sid in group.students:
        student_user = User.get_by_id(sid)
        if not student_user:
            return False, f"Student user not found: {sid}"
        if student_user.wallet.get("points", 0) < group.price_per_student:
            student_name = student_user.profile.get("name") or student_user.username
            insufficient_students.append(student_name)
        student_users.append(student_user)

    if insufficient_students:
        names_str = ", ".join(insufficient_students)
        return False, f"Cannot book class. The following students have insufficient points: {names_str}."

    # Deduct points and create transaction for each student
    for student_user in student_users:
        student_user.update_wallet(-group.price_per_student)
        Transaction.create_transaction(
            user_id=student_user.id,
            type_str="class_booking",
            points=-group.price_per_student,
            amount=0,
            status="success"
        )

    # Create the ClassModel
    cls = ClassModel.create_class(
        teacher_id=teacher.id,
        date=group.scheduled_date,
        time=group.scheduled_time,
        class_type="Group",
        board=group.board,
        max_students=group.max_students,
        subject=group.subject,
        points_required=group.price_per_student
    )

    # Mark as booked & set student counts
    # Increment current student count for each student
    for student_user in student_users:
        cls.increment_student_count(query=group.doubt)

        # Create a confirmed booking for each student
        Booking.create_booking(
            class_id=cls.id,
            student_id=student_user.id,
            teacher_id=teacher.id,
            points_used=group.price_per_student
        )

    # Mark group as confirmed/completed
    group.confirm_by_teacher(cls.id)

    # Send notifications to all members
    for sid in group.students:
        GroupNotification.create_notification(
            group_id=group.id,
            user_id=sid,
            type_str="teacher_accepted",
            message=f"Your group request for '{group.doubt}' was accepted by {teacher_user_id}! Class is now booked."
        )

    return True, "Successfully accepted and booked group class!"

def reject_group_logic(group_id, teacher_user_id):
    group = GroupModel.get_by_id(group_id)
    if not group:
        return False, "Group not found."

    teacher = Teacher.get_by_user_id(teacher_user_id)
    if not teacher or group.teacher_id != teacher.id:
        return False, "Unauthorized: You are not the assigned teacher for this group."

    if group.status != "scheduled":
        return False, f"Cannot reject. Group status is '{group.status}'."

    group.reject_by_teacher()

    # Notify creator
    GroupNotification.create_notification(
        group_id=group.id,
        user_id=group.created_by,
        type_str="teacher_rejected",
        message="The teacher rejected your group request. You can re-schedule with another teacher or time."
    )

    return True, "Successfully rejected group request."
