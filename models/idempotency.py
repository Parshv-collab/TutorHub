import datetime
from models import get_db

class Idempotency:
    @staticmethod
    def check_and_set(request_id, user_id, action, response_data=None):
        db = get_db()
        key = f"idempotent:{user_id}:{action}:{request_id}"

        # Check if exists
        existing = db.idempotency.find_one({"_id": key})
        if existing:
            # Convert both to offset-naive UTC for robust comparison
            now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
            expires_at = existing["expires_at"]
            if hasattr(expires_at, "tzinfo") and expires_at.tzinfo is not None:
                expires_at = expires_at.replace(tzinfo=None)

            if expires_at > now:
                if response_data is not None:
                    db.idempotency.update_one({"_id": key}, {"$set": {"response": response_data}})
                return {"processed": True, "response": response_data or existing.get("response", {})}
            else:
                # Delete expired
                db.idempotency.delete_one({"_id": key})

        # Set new record (offset-naive UTC)
        now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        expires_at = now + datetime.timedelta(minutes=5)
        doc = {
            "_id": key,
            "request_id": request_id,
            "user_id": user_id,
            "action": action,
            "created_at": now,
            "expires_at": expires_at,
            "response": response_data or {}
        }
        db.idempotency.insert_one(doc)
        return {"processed": False}
