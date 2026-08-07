import os
import datetime
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from config import Config

SCOPES = ['https://www.googleapis.com/auth/calendar.events']

def get_google_flow(state=None):
    """
    Returns configured Flow object for OAuth2 redirection.
    """
    client_config = {
        "web": {
            "client_id": Config.GOOGLE_CLIENT_ID,
            "project_id": "tutorhub",
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
            "client_secret": Config.GOOGLE_CLIENT_SECRET,
            "redirect_uris": [f"{Config.APP_URL}/calendar/oauth2callback"]
        }
    }

    flow = Flow.from_client_config(
        client_config,
        scopes=SCOPES,
        state=state
    )
    flow.redirect_uri = f"{Config.APP_URL}/calendar/oauth2callback"
    return flow

def sync_booking_to_google_calendar(booking, cls, student, teacher_user):
    """
    Generates a Google Calendar event if the teacher's google_tokens is linked.
    Falls back gracefully if not linked or key is mock.
    """
    if not teacher_user or not teacher_user.google_tokens:
        print("Teacher has not connected Google Calendar. Skipping calendar sync.")
        return None

    try:
        # Load credentials
        creds = Credentials.from_authorized_user_info(teacher_user.google_tokens, SCOPES)
        service = build('calendar', 'v3', credentials=creds)

        # Format dates & times
        # YYYY-MM-DD + HH:MM
        start_datetime_str = f"{cls.date}T{cls.time}:00"
        start_dt = datetime.datetime.strptime(start_datetime_str, "%Y-%m-%dT%H:%M:%S")
        # Standardize to 1-hour duration
        end_dt = start_dt + datetime.timedelta(hours=1)

        # Build event body
        event_body = {
            'summary': f'Math Class with {student.profile.get("name", "Student")}',
            'description': f'Student Query: {cls.query}\nPhoto: {cls.photo_url or "None"}',
            'start': {
                'dateTime': start_dt.isoformat(),
                'timeZone': 'UTC',
            },
            'end': {
                'dateTime': end_dt.isoformat(),
                'timeZone': 'UTC',
            },
            'attendees': [
                {'email': teacher_user.email},
                {'email': student.email}
            ],
            'reminders': {
                'useDefault': True
            }
        }

        event = service.events().insert(calendarId='primary', body=event_body).execute()

        # Save event id to booking
        from models import get_db
        from bson import ObjectId
        db = get_db()
        db.bookings.update_one(
            {"_id": ObjectId(booking.id)},
            {"$set": {"calendar_event_id": event.get('id', '')}}
        )
        return event.get('id')
    except Exception as e:
        print(f"Failed to sync Google Calendar event: {e}")
        return None
