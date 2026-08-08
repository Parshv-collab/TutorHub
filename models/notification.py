from bson import ObjectId
import datetime
from models import get_db

class Notification:
    def __init__(self, data):
        self.id = str(data["_id"])
        self.target_role = data.get("target_role", "all") # student, teacher, all
        self.title = data.get("title", "")
        self.message = data.get("message", "")
        self.created_at = data.get("created_at")

    @staticmethod
    def get_by_id(notification_id):
        db = get_db()
        try:
            data = db.notifications.find_one({"_id": ObjectId(notification_id)})
            if data:
                return Notification(data)
        except Exception:
            pass
        return None

    @staticmethod
    def create_announcement(target_role, title, message):
        db = get_db()
        doc = {
            "target_role": target_role, # student, teacher, all
            "title": title,
            "message": message,
            "created_at": datetime.datetime.now(datetime.timezone.utc)
        }
        result = db.notifications.insert_one(doc)
        doc["_id"] = result.inserted_id
        return Notification(doc)

    @staticmethod
    def get_announcements_for_user(user_role):
        db = get_db()
        # Find announcements where target_role matches user_role or is 'all'
        cursor = db.notifications.find({
            "target_role": {"$in": [user_role, "all"]}
        }).sort("created_at", -1)
        return [Notification(doc) for doc in cursor]

    @staticmethod
    def get_all_announcements():
        db = get_db()
        cursor = db.notifications.find({}).sort("created_at", -1)
        return [Notification(doc) for doc in cursor]
