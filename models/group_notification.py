from bson import ObjectId
import datetime
from models import get_db

class GroupNotification:
    def __init__(self, data):
        self.id = str(data["_id"])
        self.group_id = str(data["group_id"])
        self.user_id = str(data["user_id"])
        self.type = data.get("type", "join") # join, full, scheduled, teacher_accepted, teacher_rejected
        self.message = data.get("message", "")
        self.is_read = data.get("is_read", False)
        self.created_at = data.get("created_at")

    @staticmethod
    def create_notification(group_id, user_id, type_str, message):
        db = get_db()
        doc = {
            "group_id": ObjectId(group_id),
            "user_id": ObjectId(user_id),
            "type": type_str,
            "message": message,
            "is_read": False,
            "created_at": datetime.datetime.now(datetime.timezone.utc)
        }
        result = db.group_notifications.insert_one(doc)
        doc["_id"] = result.inserted_id
        return GroupNotification(doc)

    @staticmethod
    def get_by_user_id(user_id):
        db = get_db()
        cursor = db.group_notifications.find({"user_id": ObjectId(user_id)}).sort("created_at", -1)
        return [GroupNotification(doc) for doc in cursor]

    @staticmethod
    def get_unread_by_user_id(user_id):
        db = get_db()
        cursor = db.group_notifications.find({"user_id": ObjectId(user_id), "is_read": False}).sort("created_at", -1)
        return [GroupNotification(doc) for doc in cursor]

    @staticmethod
    def mark_all_as_read(user_id):
        db = get_db()
        db.group_notifications.update_many(
            {"user_id": ObjectId(user_id), "is_read": False},
            {"$set": {"is_read": True}}
        )
