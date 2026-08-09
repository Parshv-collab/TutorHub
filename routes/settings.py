from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from services.currency import COUNTRY_DATA, CURRENCY_DATA
from services.language import SUPPORTED_LANGUAGES

settings_bp = Blueprint("settings", __name__)

@settings_bp.route("/regional", methods=["GET", "POST"])
@login_required
def regional():
    if request.method == "POST":
        country = request.form.get("country", "").strip()
        currency = request.form.get("currency", "").strip()
        language = request.form.get("language", "").strip()

        if not country or not currency or not language:
            flash("All fields are required.", "danger")
            return redirect(url_for("settings.regional"))

        # Update in DB and model
        current_user.update_preferences(country, currency, language)
        flash("Regional settings updated successfully!", "success")
        return redirect(url_for("settings.regional"))

    return render_template(
        "profile/settings.html",
        COUNTRY_DATA=COUNTRY_DATA,
        CURRENCY_DATA=CURRENCY_DATA,
        SUPPORTED_LANGUAGES=SUPPORTED_LANGUAGES,
        current_user=current_user
    )
