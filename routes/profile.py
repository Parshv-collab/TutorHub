from flask import Blueprint, redirect, url_for, request, flash
from flask_login import login_required, current_user

profile_bp = Blueprint("profile", __name__)

@profile_bp.route("/preferences", methods=["POST"])
@login_required
def update_preferences():
    country = request.form.get("country", "").strip()
    currency = request.form.get("currency", "").strip()
    language = request.form.get("language", "").strip()

    if not country or not currency or not language:
        flash("All preferences fields are required.", "danger")
        return redirect(url_for("auth.profile"))

    current_user.update_preferences(country, currency, language)
    flash("Preferences updated successfully!", "success")
    return redirect(url_for("auth.profile"))
