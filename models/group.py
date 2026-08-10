from bson import ObjectId
import datetime
import random
import string
from models import get_db

class GroupModel:
    def __init__(self, data):
        self.id = str(data["_id"])
        self.doubt = data.get("doubt", "")
        self.teacher_id = str(data["teacher_id"]) if data.get("teacher_id") else None
        self.subject = data.get("subject", "Math")
        self.board = data.get("board", "CBSE")
        self.created_by = str(data["created_by"])
        self.max_students = data.get("max_students", 3)
        self.current_students = data.get("current_students", 1)
        self.students = [str(sid) for sid in data.get("students", [])]
        self.price_per_student = data.get("price_per_student", 0.0)
        self.status = data.get("status", "open") # open, full, scheduled, completed
        self.invite_link = data.get("invite_link", "")
        self.created_at = data.get("created_at")
        self.updated_at = data.get("updated_at")
        self.scheduled_date = data.get("scheduled_date")
        self.scheduled_time = data.get("scheduled_time")
        self.teacher_confirmed = data.get("teacher_confirmed", False)
        self.booked_class_id = str(data["booked_class_id"]) if data.get("booked_class_id") else None

    @staticmethod
    def get_by_id(group_id):
        db = get_db()
        try:
            data = db.groups.find_one({"_id": ObjectId(group_id)})
            if data:
                return GroupModel(data)
        except Exception:
            pass
        return None

    @staticmethod
    def get_by_invite_link(invite_link):
        db = get_db()
        try:
            data = db.groups.find_one({"invite_link": invite_link})
            if data:
                return GroupModel(data)
        except Exception:
            pass
        return None

    @staticmethod
    def generate_invite_code():
        # Generates a code like "group-abc123"
        letters_and_digits = string.ascii_lowercase + string.digits
        random_suffix = ''.join(random.choices(letters_and_digits, k=6))
        return f"group-{random_suffix}"

    @staticmethod
    def create_group(doubt, created_by, max_students, subject="Math", board="CBSE", teacher_id=None):
        from config import Config
        db = get_db()

        # Calculate price per student
        total_price = Config.GROUP_COST # total price for a group session is Config.GROUP_COST
        price_per_student = round(total_price / max_students, 1)

        invite_link = GroupModel.generate_invite_code()

        group_doc = {
            "doubt": doubt,
            "teacher_id": ObjectId(teacher_id) if teacher_id else None,
            "subject": subject,
            "board": board,
            "created_by": ObjectId(created_by),
            "max_students": max_students,
            "current_students": 1,
            "students": [ObjectId(created_by)],
            "price_per_student": price_per_student,
            "status": "open",
            "invite_link": invite_link,
            "created_at": datetime.datetime.now(datetime.timezone.utc),
            "updated_at": datetime.datetime.now(datetime.timezone.utc),
            "scheduled_date": None,
            "scheduled_time": None,
            "teacher_confirmed": False,
            "booked_class_id": None
        }

        result = db.groups.insert_one(group_doc)
        group_doc["_id"] = result.inserted_id
        return GroupModel(group_doc)

    def add_student(self, student_id):
        db = get_db()
        student_obj_id = ObjectId(student_id)
        if student_obj_id not in [ObjectId(sid) for sid in self.students]:
            db.groups.update_one(
                {"_id": ObjectId(self.id)},
                {
                    "$push": {"students": student_obj_id},
                    "$inc": {"current_students": 1},
                    "$set": {"updated_at": datetime.datetime.now(datetime.timezone.utc)}
                }
            )
            self.students.append(student_id)
            self.current_students += 1
            if self.current_students >= self.max_students:
                db.groups.update_one(
                    {"_id": ObjectId(self.id)},
                    {"$set": {"status": "full"}}
                )
                self.status = "full"
            return True
        return False

    def remove_student(self, student_id):
        db = get_db()
        student_obj_id = ObjectId(student_id)
        if student_obj_id in [ObjectId(sid) for sid in self.students]:
            db.groups.update_one(
                {"_id": ObjectId(self.id)},
                {
                    "$pull": {"students": student_obj_id},
                    "$inc": {"current_students": -1},
                    "$set": {
                        "status": "open", # revert back to open if it was full
                        "updated_at": datetime.datetime.now(datetime.timezone.utc)
                    }
                }
            )
            self.students.remove(student_id)
            self.current_students -= 1
            self.status = "open"
            return True
        return False

    def schedule_group(self, date, time, teacher_id):
        db = get_db()
        db.groups.update_one(
            {"_id": ObjectId(self.id)},
            {
                "$set": {
                    "scheduled_date": date,
                    "scheduled_time": time,
                    "teacher_id": ObjectId(teacher_id),
                    "status": "scheduled",
                    "updated_at": datetime.datetime.now(datetime.timezone.utc)
                }
            }
        )
        self.scheduled_date = date
        self.scheduled_time = time
        self.teacher_id = teacher_id
        self.status = "scheduled"

    def confirm_by_teacher(self, class_id):
        db = get_db()
        db.groups.update_one(
            {"_id": ObjectId(self.id)},
            {
                "$set": {
                    "teacher_confirmed": True,
                    "status": "completed", # Or 'completed' status per schema description
                    "booked_class_id": ObjectId(class_id),
                    "updated_at": datetime.datetime.now(datetime.timezone.utc)
                }
            }
        )
        self.teacher_confirmed = True
        self.status = "completed"
        self.booked_class_id = class_id

    def reject_by_teacher(self):
        db = get_db()
        db.groups.update_one(
            {"_id": ObjectId(self.id)},
            {
                "$set": {
                    "scheduled_date": None,
                    "scheduled_time": None,
                    "status": "open" if self.current_students < self.max_students else "full",
                    "updated_at": datetime.datetime.now(datetime.timezone.utc)
                }
            }
        )
        self.scheduled_date = None
        self.scheduled_time = None
        self.status = "open" if self.current_students < self.max_students else "full"
