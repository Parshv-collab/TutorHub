from bson import ObjectId
import datetime
from models import get_db

class Transaction:
    def __init__(self, data):
        self.id = str(data["_id"])
        self.user_id = str(data["user_id"])
        self.type = data.get("type", "points_purchase") # points_purchase, class_booking, refund, teacher_earning
        self.amount = data.get("amount", 0) # ₹ amount (if purchase) or 0
        self.points = data.get("points", 0) # points credited or deducted (can be positive or negative)
        self.razorpay_received = data.get("razorpay_received", 0) # after 2% cut
        self.razorpay_order_id = data.get("razorpay_order_id", "")
        self.status = data.get("status", "success") # success, failed, pending
        self.created_at = data.get("created_at")

    @staticmethod
    def get_by_id(transaction_id):
        db = get_db()
        try:
            data = db.transactions.find_one({"_id": ObjectId(transaction_id)})
            if data:
                return Transaction(data)
        except Exception:
            pass
        return None

    @staticmethod
    def create_transaction(user_id, type_str, points, amount=0, razorpay_received=0, razorpay_order_id="", status="success"):
        db = get_db()
        transaction_doc = {
            "user_id": ObjectId(user_id),
            "type": type_str,
            "amount": amount,
            "points": points,
            "razorpay_received": razorpay_received,
            "razorpay_order_id": razorpay_order_id,
            "status": status,
            "created_at": datetime.datetime.now(datetime.timezone.utc)
        }
        result = db.transactions.insert_one(transaction_doc)
        transaction_doc["_id"] = result.inserted_id
        return Transaction(transaction_doc)
