import pymongo
import mongomock
from config import Config

db_client = None
db = None

def get_db():
    global db_client, db
    if db is not None:
        return db

    if Config.USE_MONGOMOCK:
        db_client = mongomock.MongoClient()
        db = db_client.get_database("tutorhub")
    else:
        try:
            # Try connecting to real mongo, but fallback to mongomock if connection fails
            db_client = pymongo.MongoClient(Config.MONGO_URI, serverSelectionTimeoutMS=2000)
            # Force a connection check
            db_client.server_info()
            db = db_client.get_database()
        except Exception:
            # Fallback to mongomock
            db_client = mongomock.MongoClient()
            db = db_client.get_database("tutorhub")

    # Load dynamic system settings on startup
    try:
        settings = db.settings.find_one({"_id": "system_settings"})
        if settings:
            Config.POINTS_PER_RUPEE = int(settings.get("POINTS_PER_RUPEE", Config.POINTS_PER_RUPEE))
            Config.ONE_ON_ONE_COST = int(settings.get("ONE_ON_ONE_COST", Config.ONE_ON_ONE_COST))
            Config.GROUP_COST = int(settings.get("GROUP_COST", Config.GROUP_COST))
            Config.ENABLE_TEST_BOOKINGS = bool(settings.get("ENABLE_TEST_BOOKINGS", Config.ENABLE_TEST_BOOKINGS))
            Config.ENABLE_DIRECT_RAZORPAY = bool(settings.get("ENABLE_DIRECT_RAZORPAY", Config.ENABLE_DIRECT_RAZORPAY))
            Config.ENABLE_NGO_PORTAL = bool(settings.get("ENABLE_NGO_PORTAL", Config.ENABLE_NGO_PORTAL))
            Config.SITE_NAME = settings.get("SITE_NAME", Config.SITE_NAME)
            Config.SITE_LOGO = settings.get("SITE_LOGO", Config.SITE_LOGO)
            Config.SITE_TAGLINE = settings.get("SITE_TAGLINE", Config.SITE_TAGLINE)
    except Exception:
        pass

    return db
