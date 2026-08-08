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
            db = db_client.get_database("tutorhub")
        except Exception:
            # Fallback to mongomock
            db_client = mongomock.MongoClient()
            db = db_client.get_database("tutorhub")

    return db
