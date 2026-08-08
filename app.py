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

    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(student_bp, url_prefix="/student")
    app.register_blueprint(teacher_bp, url_prefix="/teacher")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(payment_bp, url_prefix="/payment")
    app.register_blueprint(calendar_bp, url_prefix="/calendar")
    app.register_blueprint(ngo_bp, url_prefix="/ngo")

    # Load any admin-saved system settings (pricing, feature flags, branding)
    # onto the Config class so they take effect immediately, app-wide.
    with app.app_context():
        try:
            from models.settings import SystemSettings
            SystemSettings.apply_to_config()
        except Exception:
            # DB may not be reachable yet at boot; defaults from Config still apply.
            pass

    @app.context_processor
    def inject_config():
        return dict(config=Config)

    @app.route("/")
    def index():
        return redirect(url_for("auth.login"))

    return app

app = create_app()
socketio = SocketIO(app)

if __name__ == "__main__":
    socketio.run(app, debug=True, host="0.0.0.0", port=5000)
