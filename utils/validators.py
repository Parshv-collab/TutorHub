import datetime

def validate_class_timing(time_str):
    """
    Validates that a class timing (HH:MM) is between 5:00 AM (05:00) and 12:00 PM (12:00) inclusive.
    """
    try:
        # Expected format HH:MM, e.g. "08:30" or "10:00"
        parts = time_str.split(":")
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 else 0

        # Timing check
        # Start: 5:00 (5 hours, 0 mins)
        # End: 12:00 (12 hours, 0 mins)
        # 12:00 is inclusive, meaning a class starting exactly at 12:00 PM is allowed.
        if hour < 5 or hour > 12:
            return False
        if hour == 12 and minute > 0:
            return False
        return True
    except Exception:
        return False
