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

def sync_teacher_calendar_slots(teacher_id):
    """
    Syncs available class slots from Google Calendar to database 'classes' collection.
    Only events with 'classes' in their name/summary are treated as bookable slots.
    """
    from models import get_db
    from models.user import User
    from models.teacher import Teacher
    from models.class_model import ClassModel
    from bson import ObjectId

    db = get_db()
    teacher = Teacher.get_by_id(teacher_id)
    if not teacher:
        return

    teacher_user = User.get_by_id(teacher.user_id)
    if not teacher_user or not teacher_user.google_tokens:
        return

    try:
        creds = Credentials.from_authorized_user_info(teacher_user.google_tokens, SCOPES)
        service = build('calendar', 'v3', credentials=creds)

        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        events_result = service.events().list(
            calendarId='primary',
            timeMin=now,
            singleEvents=True,
            orderBy='startTime'
        ).execute()
        events = events_result.get('items', [])

        for event in events:
            summary = event.get('summary', '')
            if 'classes' in summary.lower():
                start = event.get('start', {}).get('dateTime') or event.get('start', {}).get('date')
                if start and 'T' in start:
                    # Parse start datetime
                    # format can be e.g., "2026-12-15T09:30:00+05:30" or "2026-12-15T09:30:00Z"
                    # replace Z with +00:00 to support Python fromisoformat
                    if start.endswith('Z'):
                        start = start[:-1] + '+00:00'
                    dt = datetime.datetime.fromisoformat(start)
                    date_str = dt.strftime("%Y-%m-%d")
                    time_str = dt.strftime("%H:%M")

                    # Check if ClassModel already exists for this teacher, date, and time
                    existing = db.classes.find_one({
                        "teacher_id": ObjectId(teacher.id),
                        "date": date_str,
                        "time": time_str
                    })
                    if not existing:
                        # Auto-create ClassModel as available slot
                        ClassModel.create_class(
                            teacher_id=teacher.id,
                            date=date_str,
                            time=time_str,
                            class_type="1-on-1", # default to 1-on-1
                            board="CBSE", # default
                            max_students=1,
                            subject="Math",
                            points_required=10
                        )
                        print(f"Auto-created bookable class from Google Calendar: {date_str} {time_str}")

        # Update last_sync
        db.teachers.update_one(
            {"_id": ObjectId(teacher.id)},
            {"$set": {"last_sync": datetime.datetime.now(datetime.timezone.utc)}}
        )
    except Exception as e:
        print(f"Failed to sync Google Calendar slots for teacher {teacher_id}: {e}")

def sync_all_teachers_google_calendar():
    """
    Syncs calendar slots for all connected teachers.
    """
    from models import get_db
    db = get_db()
    teachers_cursor = db.teachers.find({"google_calendar_connected": True})
    for t in teachers_cursor:
        sync_teacher_calendar_slots(str(t["_id"]))
