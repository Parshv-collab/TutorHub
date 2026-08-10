import os
from dotenv import load_dotenv

# Load environment variables from .env file if it exists
load_dotenv()

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-12345")
    MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017/tutorhub")

    # Defaults to False in production, but supports mongomock fallback gracefully
    USE_MONGOMOCK = os.environ.get("USE_MONGOMOCK", "False").lower() == "true"

    # Enables test booking mock slots without requiring Google Calendar integration setup
    IS_TEST = os.environ.get("IS_TEST", "True").lower() == "true"

    # ============ BRANDING ============
    SITE_NAME = "TutorHub"
    SITE_TAGLINE = "Empower your education with premium 1-on-1 and group sessions."
    SITE_LOGO = "📚"

    # ============ LABELS ============
    LABELS = {
        "login_title": "Welcome Back",
        "login_subtitle": "Please enter your details to sign in",
        "register_title": "Create Account",
        "register_subtitle": "Join TutorHub in seconds",
        "dashboard_title": "Student Dashboard",
        "book_class_title": "Book a Class",
        "buy_points_title": "Buy Points",
        "my_bookings_title": "My Bookings",
        "profile_title": "My Profile",
        "change_password_title": "Change Password",
        "admin_dashboard_title": "Admin Operations Panel",
        "ngo_dashboard_title": "NGO Dashboard",
        "teacher_dashboard_title": "Teacher Dashboard",
        "manage_classes_title": "Manage Classes",
        "earnings_title": "Earnings",
        "forgot_password_title": "Reset Password",
        "reset_password_title": "Reset Password",
        "login_button": "Sign In →",
        "register_button": "Create Account →",
        "book_button": "Book Class",
        "buy_points_button": "Buy Points",
        "save_changes_button": "Save Changes",
        "cancel_button": "Cancel",
        "change_password_button": "Change Password",
        "send_otp_button": "Send OTP",
        "reset_password_button": "Reset Password",
        "back_to_login": "← Back to Login",
        "back_to_dashboard": "← Back to Dashboard",
        "forgot_password_link": "Forgot password?",
        "new_to_tutorhub": "New to TutorHub?",
        "already_have_account": "Already have an account?",
        "create_account_link": "Create an account",
        "sign_in_link": "Sign in",
        "logout_button": "Logout",
        "welcome_back": "Welcome Back",
        "good_morning": "Good Morning",
        "good_afternoon": "Good Afternoon",
        "good_evening": "Good Evening",
        "good_night": "Good Night",
        "no_sessions_available": "No Sessions Available Right Now",
        "no_sessions_description": "Our expert teachers are scheduling new lessons daily. Please check.",
        "wallet_balance": "Wallet Balance",
        "point_valuation": "Point Valuation System",
        "one_on_one_cost": "1-on-1 Session: {points} pts (₹{rupees})",
        "group_cost": "Group Session: {points} pts (₹{rupees})",
        "point_value": "1 point = ₹{value}",
        "level_progress": "Level {level} ({label})",
        "points_to_next_level": "{points} points to next level",
        "test_session_badge": "🧪 Test Session",
        "test_session_label": "Free — No points required",
        "refer_student": "Refer a Student",
        "referral_directory": "Referral Directory",
        "total_referred": "Total Referred",
        "enrolled_users": "Enrolled Users",
        "pending_signup": "Pending Signup",
        "conversion_rate": "Conversion Rate",
        "manage_users": "Manage Users",
        "teacher_approvals": "Teacher Approvals",
        "audit_transactions": "Audit Transactions",
        "point_refunds": "Point Refunds",
        "total_revenue": "Total Revenue (INR)",
        "active_bookings": "Active Bookings",
        "activity_logs": "Activity Logs",
        "student_full_name": "Student's Full Name",
        "email_address": "Email Address",
        "phone_number": "Phone Number",
        "username_label": "Username",
        "password_label": "Password",
        "old_password": "Old Password",
        "new_password": "New Password",
        "confirm_password": "Confirm Password",
        "confirm_new_password": "Confirm New Password",
        "select_teacher": "Select Teacher",
        "class_type": "Class Type",
        "date_label": "Date",
        "time_label": "Time",
        "board_label": "Board",
        "query_label": "Your Query",
        "upload_photo_label": "Upload Photo",
        "photo_required": "Photo is required",
        "enter_username": "Enter your username",
        "enter_password": "Enter your password",
        "enter_email": "Enter your email",
        "enter_otp": "Enter 6-digit OTP",
        "enter_new_password": "Enter new password",
        "enter_old_password": "Enter your current password",
        "choose_username": "Choose a username",
        "create_password": "Create a password",
        "confirm_new_password_placeholder": "Confirm new password",
    }

    # ============ BUSINESS LOGIC ============
    POINTS_PER_RUPEE = 1  # 1 point = ₹1

    # Class costs in points
    ONE_ON_ONE_COST = 10
    GROUP_COST = 5
    TEST_CLASS_COST = 0

    # Class timing restrictions
    CLASS_START_HOUR = 5  # 5:00 AM
    CLASS_END_HOUR = 12   # 12:00 PM

    # Wallet rules
    MINIMUM_BALANCE = 0
    POINTS_EXPIRY_DAYS = 365  # 1 year (optional)

    # ============ FEATURE FLAGS ============
    ENABLE_TEST_BOOKINGS = True
    ENABLE_DIRECT_RAZORPAY = False
    ENABLE_NGO_PORTAL = True
    ENABLE_EMAIL_OTP = True
    ENABLE_DARK_MODE = False
    ENABLE_TRANSLATION = os.environ.get("ENABLE_TRANSLATION", "True").lower() == "true"

    # ============ API KEYS ============
    RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "rzp_test_tutorhub")
    RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "rzp_secret_tutorhub")
    RAZORPAY_MODE = os.getenv("RAZORPAY_MODE", "test")  # test or live

    # ============ URLS ============
    RAZORPAY_API_URL = "https://api.razorpay.com/v1/"
    GOOGLE_CALENDAR_LINK = "https://calendar.google.com/calendar/embed?src="
    DOCUMENTATION_URL = "https://github.com/Parshv-collab/TutorHub"

    # ============ HELPERS ============
    @staticmethod
    def get_point_value(points):
        """Convert points to rupees."""
        return points * Config.POINTS_PER_RUPEE

    @staticmethod
    def get_rupee_value(rupees):
        """Convert rupees to points."""
        return rupees // Config.POINTS_PER_RUPEE

    @staticmethod
    def get_class_cost(class_type):
        """Get cost of a class in points."""
        if class_type == "1-on-1":
            return Config.ONE_ON_ONE_COST
        elif class_type == "group":
            return Config.GROUP_COST
        elif class_type == "test":
            return Config.TEST_CLASS_COST
        return 0

    @classmethod
    def load_from_db(cls):
        try:
            from models import get_db
            db = get_db()
            settings = db.settings.find_one({"_id": "system_settings"})
            if settings:
                cls.POINTS_PER_RUPEE = int(settings.get("POINTS_PER_RUPEE", cls.POINTS_PER_RUPEE))
                cls.ONE_ON_ONE_COST = int(settings.get("ONE_ON_ONE_COST", cls.ONE_ON_ONE_COST))
                cls.GROUP_COST = int(settings.get("GROUP_COST", cls.GROUP_COST))
                cls.ENABLE_TEST_BOOKINGS = bool(settings.get("ENABLE_TEST_BOOKINGS", cls.ENABLE_TEST_BOOKINGS))
                cls.ENABLE_DIRECT_RAZORPAY = bool(settings.get("ENABLE_DIRECT_RAZORPAY", cls.ENABLE_DIRECT_RAZORPAY))
                cls.ENABLE_NGO_PORTAL = bool(settings.get("ENABLE_NGO_PORTAL", cls.ENABLE_NGO_PORTAL))
                cls.SITE_NAME = settings.get("SITE_NAME", cls.SITE_NAME)
                cls.SITE_LOGO = settings.get("SITE_LOGO", cls.SITE_LOGO)
                cls.SITE_TAGLINE = settings.get("SITE_TAGLINE", cls.SITE_TAGLINE)
        except Exception:
            pass
