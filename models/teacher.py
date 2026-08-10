from bson import ObjectId
import datetime
from models import get_db

class Teacher:
    def __init__(self, teacher_data):
        self.id = str(teacher_data["_id"])
        self.user_id = str(teacher_data["user_id"])
        self.subjects = teacher_data.get("subjects", ["Math"])
        self.bio = teacher_data.get("bio", "Experienced Math teacher")
        self.hourly_rate = teacher_data.get("hourly_rate", 10)
        self.is_verified = teacher_data.get("is_verified", False)
        self.earnings = teacher_data.get("earnings", {"total_points": 0, "total_sessions": 0})
        self.created_at = teacher_data.get("created_at")
        self.qualification = teacher_data.get("qualification", "Certified Tutor")
        self.availability = teacher_data.get("availability", {
            "monday": [], "tuesday": [], "wednesday": [], "thursday": [], "friday": [], "saturday": [], "sunday": []
        })
        self.manual_availability = teacher_data.get("manual_availability", {
            "monday": [], "tuesday": [], "wednesday": [], "thursday": [], "friday": [], "saturday": [], "sunday": []
        })

    def update_availability(self, availability_data):
        db = get_db()
        db.teachers.update_one(
            {"_id": ObjectId(self.id)},
            {"$set": {
                "availability": availability_data,
                "manual_availability": availability_data
            }}
        )
        self.availability = availability_data
        self.manual_availability = availability_data

    @staticmethod
    def get_by_user_id(user_id):
        db = get_db()
        try:
            data = db.teachers.find_one({"user_id": ObjectId(user_id)})
            if data:
                return Teacher(data)
        except Exception:
            pass
        return None

    @staticmethod
    def get_by_id(teacher_id):
        db = get_db()
        try:
            data = db.teachers.find_one({"_id": ObjectId(teacher_id)})
            if data:
                return Teacher(data)
        except Exception:
            pass
        return None

    @staticmethod
    def create_teacher(user_id, subjects=None, bio="Experienced Math teacher", hourly_rate=10, qualification="Certified Tutor"):
        db = get_db()
        if subjects is None:
            subjects = ["Math"]

        teacher_doc = {
            "user_id": ObjectId(user_id),
            "subjects": subjects,
            "bio": bio,
            "hourly_rate": hourly_rate,
            "is_verified": False, # Teachers must be verified by Admin
            "earnings": {"total_points": 0, "total_sessions": 0},
            "qualification": qualification,
            "created_at": datetime.datetime.now(datetime.timezone.utc)
        }
        result = db.teachers.insert_one(teacher_doc)
        teacher_doc["_id"] = result.inserted_id
        return Teacher(teacher_doc)

    def verify(self, verify_status=True):
        db = get_db()
        db.teachers.update_one(
            {"_id": ObjectId(self.id)},
            {"$set": {"is_verified": verify_status}}
        )
        self.is_verified = verify_status

    def add_earnings(self, points):
        db = get_db()
        db.teachers.update_one(
            {"_id": ObjectId(self.id)},
            {
                "$inc": {
                    "earnings.total_points": points,
                    "earnings.total_sessions": 1
                }
            }
        )
        self.earnings["total_points"] += points
        self.earnings["total_sessions"] += 1
