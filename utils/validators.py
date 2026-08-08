import datetime

def validate_class_timing(time_str):
    """
    Validates that a class timing (HH:MM) is a valid time.
    """
    try:
        # Expected format HH:MM, e.g. "08:30" or "10:00" or "23:59"
        parts = time_str.split(":")
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 else 0

        # Validate that hour and minute represent a valid 24-hour time
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return True
        return False
    except Exception:
        return False

def is_time_in_slot(time_str, slot_str):
    """
    Checks if time_str (e.g. '09:30') is within slot_str (e.g. '09:00-10:00').
    """
    try:
        t_hour, t_min = map(int, time_str.split(":"))
        slot_start, slot_end = slot_str.split("-")
        s_start_hour, s_start_min = map(int, slot_start.strip().split(":"))
        s_end_hour, s_end_min = map(int, slot_end.strip().split(":"))

        t_val = t_hour * 60 + t_min
        start_val = s_start_hour * 60 + s_start_min
        end_val = s_end_hour * 60 + s_end_min

        return start_val <= t_val <= end_val
    except Exception:
        return False
