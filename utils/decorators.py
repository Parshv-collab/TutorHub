from functools import wraps
from flask import redirect, url_for
from flask_login import current_user


def admin_required(f):
    """
    Restricts a route to authenticated users with the 'admin' role.
    Always pair with @login_required (placed above this decorator) so
    unauthenticated users are sent to the login page first.
    """
    @wraps(f)
    def decorated_view(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != "admin":
            return redirect(url_for("auth.dashboard_redirect"))
        return f(*args, **kwargs)
    return decorated_view
