from bson import ObjectId
import datetime
import bcrypt
from flask_login import UserMixin
from models import get_db

class User(UserMixin):
    def __init__(self, user_data):
        self.id = str(user_data["_id"])
        self.username = user_data["username"]
        self.email = user_data["email"]
        self.password_hash = user_data["password_hash"]
        self.role = user_data["role"] # student, teacher, admin
        self.wallet = user_data.get("wallet", {"points": 0})
        self.profile = user_data.get("profile", {"name": "", "phone": ""})
        self.board = user_data.get("board", "Other") # CBSE, ICSE, State, Other
        self.created_at = user_data.get("created_at")
        self.google_tokens = user_data.get("google_tokens", None)
        self.is_disabled = user_data.get("is_disabled", False)
        self.country = user_data.get("country", "India")
        self.currency = user_data.get("currency", "INR")
        self.language = user_data.get("language", "en")

    @staticmethod
    def get_by_id(user_id):
        db = get_db()
        try:
            user_data = db.users.find_one({"_id": ObjectId(user_id)})
            if user_data:
                return User(user_data)
        except Exception:
            pass
        return None

    @staticmethod
    def get_by_email(email):
        db = get_db()
        user_data = db.users.find_one({"email": email.lower().strip()})
        if user_data:
            return User(user_data)
        return None

    @staticmethod
    def get_by_username(username):
        db = get_db()
        user_data = db.users.find_one({"username": username.lower().strip()})
        if user_data:
            return User(user_data)
        return None

    @staticmethod
    def create_user(username, email, password, role, name="", phone="", board="Other", qualification="Certified Tutor", country="India", currency="INR", language="en"):
        db = get_db()
        password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

        # Initial wallet balance: students start with 0 (or can buy), teachers start with 0, admins 0
        user_doc = {
            "username": username.lower().strip(),
            "email": email.lower().strip(),
            "password_hash": password_hash,
            "role": role,
            "wallet": {"points": 0},
            "profile": {"name": name, "phone": phone},
            "board": board,
            "created_at": datetime.datetime.now(datetime.timezone.utc),
            "google_tokens": None,
            "is_disabled": False,
            "country": country,
            "currency": currency,
            "language": language
        }

        result = db.users.insert_one(user_doc)
        user_doc["_id"] = result.inserted_id

        # If user is a teacher, also create a corresponding Teacher profile
        if role == "teacher":
            from models.teacher import Teacher
            Teacher.create_teacher(result.inserted_id, qualification=qualification)

        return User(user_doc)

    def check_password(self, password):
        try:
            return bcrypt.checkpw(password.encode('utf-8'), self.password_hash.encode('utf-8'))
        except Exception:
            return False

    def update_wallet(self, points_delta):
        db = get_db()
        new_points = max(0, self.wallet.get("points", 0) + points_delta)
        db.users.update_one(
            {"_id": ObjectId(self.id)},
            {"$set": {"wallet.points": new_points}}
        )
        self.wallet["points"] = new_points
        return new_points

    def save_google_tokens(self, tokens):
        db = get_db()
        db.users.update_one(
            {"_id": ObjectId(self.id)},
            {"$set": {"google_tokens": tokens}}
        )
        self.google_tokens = tokens

    def update_profile(self, name, phone, board=None):
        db = get_db()
        sets = {
            "profile.name": name,
            "profile.phone": phone
        }
        if board is not None:
            sets["board"] = board
            self.board = board

        db.users.update_one(
            {"_id": ObjectId(self.id)},
            {"$set": sets}
        )
        self.profile["name"] = name
        self.profile["phone"] = phone

    def update_preferences(self, country, currency, language):
        db = get_db()
        db.users.update_one(
            {"_id": ObjectId(self.id)},
            {"$set": {
                "country": country,
                "currency": currency,
                "language": language
            }}
        )
        self.country = country
        self.currency = currency
        self.language = language
