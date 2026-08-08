from bson import ObjectId
import datetime
from models import get_db

class ClassModel:
    def __init__(self, data):
        self.id = str(data["_id"])
        self.teacher_id = str(data["teacher_id"])
        self.subject = data.get("subject", "Math")
        self.date = data["date"] # YYYY-MM-DD
        self.time = data["time"] # HH:MM (5:00 AM to 12:00 PM only)
        self.class_type = data.get("class_type", "1-on-1") # 1-on-1, Group
        self.points_required = data.get("points_required", 10) # 1-on-1 = 10, Group = 5
        self.board = data.get("board", "CBSE") # CBSE, ICSE, State, Other
        self.max_students = data.get("max_students", 1) # 1-on-1 is always 1, Group can be more
        self.current_students = data.get("current_students", 0)
        self.status = data.get("status", "available") # available, completed, cancelled
        self.query = data.get("query", "")
        self.photo_url = data.get("photo_url", "")
        self.cancel_reason = data.get("cancel_reason", "")
        self.created_at = data.get("created_at")

    @staticmethod
    def get_by_id(class_id):
        db = get_db()
        try:
            data = db.classes.find_one({"_id": ObjectId(class_id)})
            if data:
                return ClassModel(data)
        except Exception:
            pass
        return None

    @staticmethod
    def create_class(teacher_id, date, time, class_type="1-on-1", board="CBSE", max_students=1, subject="Math", points_required=None):
        db = get_db()
        if points_required is None:
            points_required = 10 if class_type == "1-on-1" else 5
        else:
            try:
                points_required = int(points_required)
            except (ValueError, TypeError):
                points_required = 10 if class_type == "1-on-1" else 5

        if class_type == "1-on-1":
            max_students = 1

        class_doc = {
            "teacher_id": ObjectId(teacher_id),
            "subject": subject,
            "date": date,
            "time": time,
            "class_type": class_type,
            "points_required": points_required,
            "board": board,
            "max_students": max_students,
            "current_students": 0,
            "status": "available",
            "query": "",
            "photo_url": "",
            "created_at": datetime.datetime.now(datetime.timezone.utc)
        }

        result = db.classes.insert_one(class_doc)
        class_doc["_id"] = result.inserted_id
        return ClassModel(class_doc)

    def increment_student_count(self, query="", photo_url=""):
        db = get_db()
        # If it's a 1-on-1, once booked it becomes unavailable or update the status
        self.current_students += 1
        updates = {
            "current_students": self.current_students
        }
        if query:
            updates["query"] = query
        if photo_url:
            updates["photo_url"] = photo_url

        if self.current_students >= self.max_students:
            updates["status"] = "booked"
            self.status = "booked"

        db.classes.update_one(
            {"_id": ObjectId(self.id)},
            {"$set": updates}
        )
        self.query = query if query else self.query
        self.photo_url = photo_url if photo_url else self.photo_url

    def mark_completed(self):
        db = get_db()
        db.classes.update_one(
            {"_id": ObjectId(self.id)},
            {"$set": {"status": "completed"}}
        )
        self.status = "completed"

    def mark_cancelled(self, reason=""):
        db = get_db()
        updates = {"status": "cancelled"}
        if reason:
            updates["cancel_reason"] = reason
        db.classes.update_one(
            {"_id": ObjectId(self.id)},
            {"$set": updates}
        )
        self.status = "cancelled"
        if reason:
            self.cancel_reason = reason
