from flask import Blueprint, redirect, request, url_for, flash, session
from flask_login import login_required, current_user
from services.calendar import get_google_flow
from models.user import User

calendar_bp = Blueprint("calendar", __name__)

@calendar_bp.route("/connect")
@login_required
def connect():
    if current_user.role != "teacher":
        flash("Only teachers can sync Google Calendar.", "warning")
        return redirect(url_for("auth.dashboard_redirect"))

    flow = get_google_flow()
    authorization_url, state = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true',
        prompt='consent'
    )
    session['oauth_state'] = state
    return redirect(authorization_url)

@calendar_bp.route("/oauth2callback")
@login_required
def oauth2callback():
    import datetime
    from models import get_db
    from bson import ObjectId

    state = session.get('oauth_state')
    flow = get_google_flow(state=state)

    flow.fetch_token(authorization_response=request.url)
    credentials = flow.credentials

    # Save tokens to teacher User
    tokens = {
        'token': credentials.token,
        'refresh_token': credentials.refresh_token,
        'token_uri': credentials.token_uri,
        'client_id': credentials.client_id,
        'client_secret': credentials.client_secret,
        'scopes': credentials.scopes
    }

    teacher_user = User.get_by_id(current_user.id)
    if teacher_user:
        teacher_user.save_google_tokens(tokens)

    # Save specific fields to teachers collection
    db = get_db()
    db.teachers.update_one(
        {"user_id": ObjectId(current_user.id)},
        {"$set": {
            "google_calendar_connected": True,
            "google_refresh_token": credentials.refresh_token,
            "google_calendar_id": "primary",
            "last_sync": datetime.datetime.now(datetime.timezone.utc)
        }}
    )

    flash("Google Calendar connected successfully!", "success")
    return redirect(url_for("teacher.dashboard"))
