import pymongo
import mongomock
from config import Config

db_client = None
db = None

def get_db():
    global db_client, db
    if db is not None:
        return db

    print("[DEBUG MongoDB] Initializing MongoDB connection...", flush=True)

    if Config.USE_MONGOMOCK:
        print("[DEBUG MongoDB] Config.USE_MONGOMOCK is True. Using mongomock.", flush=True)
        db_client = mongomock.MongoClient()
        db = db_client.get_database("tutorhub")
        print("[DEBUG MongoDB] Connected to mongomock database: 'tutorhub'", flush=True)
    else:
        print(f"[DEBUG MongoDB] Config.USE_MONGOMOCK is False. Attempting to connect to real MongoDB at URI: {Config.MONGO_URI}", flush=True)
        try:
            # Try connecting to real mongo, but fallback to mongomock if connection fails
            db_client = pymongo.MongoClient(Config.MONGO_URI, serverSelectionTimeoutMS=2000)
            # Force a connection check
            info = db_client.server_info()
            db = db_client.get_database()
            print(f"[DEBUG MongoDB] SUCCESS! Connected to real MongoDB.", flush=True)
            print(f"[DEBUG MongoDB] Server Info: {info}", flush=True)
            print(f"[DEBUG MongoDB] Database name: {db.name}", flush=True)
        except Exception as e:
            print(f"[DEBUG MongoDB] FAILURE! Could not connect to real MongoDB.", flush=True)
            print(f"[DEBUG MongoDB] Error Details: {e}", flush=True)
            print("[DEBUG MongoDB] Falling back to mongomock gracefully...", flush=True)
            # Fallback to mongomock
            db_client = mongomock.MongoClient()
            db = db_client.get_database("tutorhub")
            print("[DEBUG MongoDB] Connected to mongomock database fallback: 'tutorhub'", flush=True)

    return db
