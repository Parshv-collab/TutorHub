from bson import ObjectId
import datetime
from models import get_db

# Valid announcement audiences
AUDIENCES = ("all", "students", "teachers")


class Notification:
    """
    In-app announcement broadcast by an admin to a group of users.
    Stored centrally in MongoDB; `get_for_user` can be used by any
    dashboard that wants to surface these to a logged-in user.
    """

    def __init__(self, data):
        self.id = str(data["_id"])
        self.title = data.get("title", "")
        self.message = data.get("message", "")
        self.audience = data.get("audience", "all")
        self.sent_by = str(data["sent_by"]) if data.get("sent_by") else None
        self.sent_by_name = data.get("sent_by_name", "Admin")
        self.recipient_count = data.get("recipient_count", 0)
        self.created_at = data.get("created_at")

    @staticmethod
    def create_notification(title, message, audience, sent_by, sent_by_name="Admin"):
        db = get_db()

        if audience not in AUDIENCES:
            audience = "all"

        # Work out roughly how many accounts this announcement reaches
        role_filter = {}
        if audience == "students":
            role_filter = {"role": "student"}
        elif audience == "teachers":
            role_filter = {"role": "teacher"}
        recipient_count = db.users.count_documents(role_filter)

        doc = {
            "title": title.strip(),
            "message": message.strip(),
            "audience": audience,
            "sent_by": ObjectId(sent_by) if sent_by else None,
            "sent_by_name": sent_by_name,
            "recipient_count": recipient_count,
            "created_at": datetime.datetime.now(datetime.timezone.utc),
        }
        result = db.notifications.insert_one(doc)
        doc["_id"] = result.inserted_id
        return Notification(doc)

    @staticmethod
    def get_all(limit=100):
        db = get_db()
        cursor = db.notifications.find({}).sort("created_at", -1).limit(limit)
        return [Notification(d) for d in cursor]

    @staticmethod
    def get_for_user(role, limit=20):
        """
        Fetch announcements relevant to a given user role (student/teacher/etc),
        most recent first. Available for wiring into student/teacher dashboards.
        """
        db = get_db()
        audience_match = ["all"]
        if role == "student":
            audience_match.append("students")
        elif role == "teacher":
            audience_match.append("teachers")

        cursor = db.notifications.find(
            {"audience": {"$in": audience_match}}
        ).sort("created_at", -1).limit(limit)
        return [Notification(d) for d in cursor]
