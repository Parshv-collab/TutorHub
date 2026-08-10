import os
import sys

from flask import Flask, render_template, redirect, url_for, flash, request
from flask_login import LoginManager
from flask_socketio import SocketIO

# Add project to path if needed
sys.path.append(os.path.abspath(os.path.dirname(__file__)))

from config import Config
from models import get_db
from models.user import User

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # Init Login Manager
    login_manager = LoginManager()
    login_manager.login_view = "auth.login"
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return User.get_by_id(user_id)

    # Block restricted/disabled users from accessing the platform
    @app.before_request
    def check_restricted_user():
        from flask_login import current_user
        from flask import request, render_template

        if current_user.is_authenticated and getattr(current_user, "is_disabled", False):
            exempt_routes = ["auth.logout", "static"]
            if request.endpoint and request.endpoint not in exempt_routes:
                return render_template("auth/restricted.html"), 403

    # Blueprints
    from routes.auth import auth_bp
    from routes.student import student_bp
    from routes.teacher import teacher_bp
    from routes.admin import admin_bp
    from routes.payment import payment_bp
    from routes.calendar_routes import calendar_bp
    from routes.ngo import ngo_bp
    from routes.settings import settings_bp
    from routes.profile import profile_bp
    from routes.groups import groups_bp

    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(student_bp, url_prefix="/student")
    app.register_blueprint(teacher_bp, url_prefix="/teacher")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(payment_bp, url_prefix="/payment")
    app.register_blueprint(calendar_bp, url_prefix="/calendar")
    app.register_blueprint(ngo_bp, url_prefix="/ngo")
    app.register_blueprint(settings_bp, url_prefix="/settings")
    app.register_blueprint(profile_bp, url_prefix="/profile")
    app.register_blueprint(groups_bp)

    # Multi-language & Multi-currency support helpers
    def get_user_currency():
        from flask import session, request
        from flask_login import current_user
        from services.currency import detect_country_currency_by_ip

        if current_user and current_user.is_authenticated:
            return getattr(current_user, "currency", "INR") or "INR"
        if "currency" in session:
            return session["currency"]

        user_ip = request.headers.get("X-Forwarded-For", request.remote_addr) or ""
        if "," in user_ip:
            user_ip = user_ip.split(",")[0].strip()
        country, currency = detect_country_currency_by_ip(user_ip)
        session["country"] = country
        session["currency"] = currency
        return currency

    def get_user_language():
        from flask import session, request
        from flask_login import current_user
        from services.language import get_browser_language

        if current_user and current_user.is_authenticated:
            return getattr(current_user, "language", "en") or "en"
        if "language" in session:
            return session["language"]

        lang = get_browser_language(request)
        session["language"] = lang
        return lang

    def format_price_helper(points_or_rupees, is_points=False):
        from services.currency import format_currency
        if is_points:
            rupees = Config.get_point_value(points_or_rupees)
        else:
            rupees = points_or_rupees
        curr = get_user_currency()
        return format_currency(rupees, curr)

    class LazyTranslationDict:
        def __init__(self, original_dict, lang):
            self._original_dict = original_dict
            self._lang = lang
            self._cached_translations = {}

        def __getitem__(self, key):
            if key not in self._original_dict:
                raise KeyError(key)
            val = self._original_dict[key]
            if self._lang == "en" or not isinstance(val, str):
                return val
            if key not in self._cached_translations:
                from services.language import translate_text
                self._cached_translations[key] = translate_text(val, self._lang)
            return self._cached_translations[key]

        def __getattr__(self, name):
            try:
                return self[name]
            except KeyError:
                raise AttributeError(name)

        def get(self, key, default=None):
            try:
                return self[key]
            except KeyError:
                return default

    @app.context_processor
    def inject_config():
        from flask import session
        from services.language import translate_text, SUPPORTED_LANGUAGES
        from services.currency import COUNTRY_DATA, CURRENCY_DATA

        # Ensure database overrides are loaded dynamically
        Config.load_from_db()

        lang = get_user_language()
        curr = get_user_currency()

        # Lazy translation of LABELS to avoid blocking API queries at startup
        translated_labels = LazyTranslationDict(Config.LABELS, lang)

        class TranslatedConfig:
            # Site tagline & logo - translate lazily or instantly
            @property
            def SITE_NAME(self):
                return translate_text(Config.SITE_NAME, lang)

            @property
            def SITE_TAGLINE(self):
                return translate_text(Config.SITE_TAGLINE, lang)

            SITE_LOGO = Config.SITE_LOGO

            # Re-expose config class methods and flags
            POINTS_PER_RUPEE = Config.POINTS_PER_RUPEE
            ONE_ON_ONE_COST = Config.ONE_ON_ONE_COST
            GROUP_COST = Config.GROUP_COST
            TEST_CLASS_COST = Config.TEST_CLASS_COST
            ENABLE_TEST_BOOKINGS = Config.ENABLE_TEST_BOOKINGS
            ENABLE_DIRECT_RAZORPAY = Config.ENABLE_DIRECT_RAZORPAY
            ENABLE_NGO_PORTAL = Config.ENABLE_NGO_PORTAL
            ENABLE_EMAIL_OTP = Config.ENABLE_EMAIL_OTP
            ENABLE_DARK_MODE = Config.ENABLE_DARK_MODE
            RAZORPAY_KEY_ID = Config.RAZORPAY_KEY_ID
            RAZORPAY_MODE = Config.RAZORPAY_MODE
            DOCUMENTATION_URL = Config.DOCUMENTATION_URL

            @staticmethod
            def get_point_value(points):
                return Config.get_point_value(points)

            @staticmethod
            def get_rupee_value(rupees):
                return Config.get_rupee_value(rupees)

            @staticmethod
            def get_class_cost(class_type):
                return Config.get_class_cost(class_type)

            @property
            def LABELS(self):
                return translated_labels

        return dict(
            config=TranslatedConfig(),
            _=lambda text: translate_text(text, lang),
            format_price=format_price_helper,
            get_user_currency=get_user_currency,
            get_user_language=get_user_language,
            CURRENCY_DATA=CURRENCY_DATA,
            COUNTRY_DATA=COUNTRY_DATA,
            SUPPORTED_LANGUAGES=SUPPORTED_LANGUAGES
        )

    @app.route("/")
    def index():
        return redirect(url_for("auth.login"))

    return app

app = create_app()
socketio = SocketIO(app)

def start_calendar_sync_bg():
    import threading
    import time
    from services.calendar import sync_all_teachers_google_calendar

    def run_sync():
        time.sleep(10) # Initial sleep
        while True:
            try:
                with app.app_context():
                    sync_all_teachers_google_calendar()
            except Exception as e:
                print(f"Error in calendar sync thread: {e}")
            time.sleep(1800) # 30 minutes

    thread = threading.Thread(target=run_sync, daemon=True)
    thread.start()

start_calendar_sync_bg()

if __name__ == "__main__":
    socketio.run(app, debug=True, host="0.0.0.0", port=5000)
