import os
from dotenv import load_dotenv

# Load environment variables from .env file if it exists
load_dotenv()

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-12345")
    MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017/tutorhub")

    RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "rzp_test_tutorhub")
    RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "rzp_secret_tutorhub")

    GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "google-client-id-here")
    GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "google-client-secret-here")
    APP_URL = os.environ.get("APP_URL", "http://localhost:5000")

    # Defaults to False in production, but supports mongomock fallback gracefully
    USE_MONGOMOCK = os.environ.get("USE_MONGOMOCK", "False").lower() == "true"

    # Enables test booking mock slots without requiring Google Calendar integration setup
    IS_TEST = os.environ.get("IS_TEST", "True").lower() == "true"

    MEET_LINK = os.environ.get("MEET_LINK", "https://meet.google.com/abc-defg-hij")
