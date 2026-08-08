import datetime
from models import get_db

# Default values, used the first time this app runs (before an admin
# has ever saved anything to the settings collection).
DEFAULTS = {
    "points_per_rupee": 1,
    "one_on_one_cost": 10,
    "group_cost": 5,
    "enable_test_bookings": True,
    "enable_ngo_portal": True,
    "enable_direct_razorpay": False,
    "site_name": "TutorHub",
    "site_tagline": "Empower your education with premium 1-on-1 and group sessions.",
    "site_logo": "📚",
}


class SystemSettings:
    """
    Persists admin-editable system settings (pricing, feature flags, branding)
    in MongoDB, and mirrors them onto the live `Config` class so the rest of
    the app (which reads `Config.X` directly) picks up changes immediately
    without a restart.
    """

    DOC_ID = "site_settings"

    @staticmethod
    def get_settings():
        db = get_db()
        doc = db.settings.find_one({"_id": SystemSettings.DOC_ID})
        settings = dict(DEFAULTS)
        if doc:
            for key in DEFAULTS:
                if key in doc:
                    settings[key] = doc[key]
        return settings

    @staticmethod
    def update_settings(**kwargs):
        db = get_db()
        updates = {k: v for k, v in kwargs.items() if k in DEFAULTS}
        updates["updated_at"] = datetime.datetime.now(datetime.timezone.utc)

        db.settings.update_one(
            {"_id": SystemSettings.DOC_ID},
            {"$set": updates},
            upsert=True,
        )

        SystemSettings.apply_to_config()
        return SystemSettings.get_settings()

    @staticmethod
    def apply_to_config():
        """Load the current settings from the DB onto the Config class."""
        from config import Config

        settings = SystemSettings.get_settings()
        Config.POINTS_PER_RUPEE = settings["points_per_rupee"]
        Config.ONE_ON_ONE_COST = settings["one_on_one_cost"]
        Config.GROUP_COST = settings["group_cost"]
        Config.ENABLE_TEST_BOOKINGS = settings["enable_test_bookings"]
        Config.ENABLE_NGO_PORTAL = settings["enable_ngo_portal"]
        Config.ENABLE_DIRECT_RAZORPAY = settings["enable_direct_razorpay"]
        Config.SITE_NAME = settings["site_name"]
        Config.SITE_TAGLINE = settings["site_tagline"]
        Config.SITE_LOGO = settings["site_logo"]
