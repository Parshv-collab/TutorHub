from bson import ObjectId
import datetime
from models import get_db

class Booking:
    def __init__(self, data):
        self.id = str(data["_id"])
        self.class_id = str(data["class_id"])
        self.student_id = str(data["student_id"])
        self.teacher_id = str(data["teacher_id"])
        self.points_used = data.get("points_used", 10)
        self.status = data.get("status", "confirmed") # confirmed, cancelled, completed
        self.calendar_event_id = data.get("calendar_event_id", "")
        self.created_at = data.get("created_at")

    @staticmethod
    def get_by_id(booking_id):
        db = get_db()
        try:
            data = db.bookings.find_one({"_id": ObjectId(booking_id)})
            if data:
                return Booking(data)
        except Exception:
            pass
        return None

    @staticmethod
    def create_booking(class_id, student_id, teacher_id, points_used, calendar_event_id=""):
        db = get_db()
        booking_doc = {
            "class_id": ObjectId(class_id),
            "student_id": ObjectId(student_id),
            "teacher_id": ObjectId(teacher_id),
            "points_used": points_used,
            "status": "confirmed",
            "calendar_event_id": calendar_event_id,
            "created_at": datetime.datetime.now(datetime.timezone.utc)
        }
        result = db.bookings.insert_one(booking_doc)
        booking_doc["_id"] = result.inserted_id
        return Booking(booking_doc)

    def cancel_booking(self):
        db = get_db()
        db.bookings.update_one(
            {"_id": ObjectId(self.id)},
            {"$set": {"status": "cancelled"}}
        )
        self.status = "cancelled"

    def complete_booking(self):
        db = get_db()
        db.bookings.update_one(
            {"_id": ObjectId(self.id)},
            {"$set": {"status": "completed"}}
        )
        self.status = "completed"
