"""WIB production-window policy shared by the app and job runner."""
from datetime import datetime, time
from zoneinfo import ZoneInfo

WIB = ZoneInfo("Asia/Jakarta")
WORK_START = time(19, 0)
WORK_END = time(10, 0)


def is_production_window(now=None):
    """Return True from 19:00 inclusive until 10:00 exclusive, in WIB."""
    current = now or datetime.now(WIB)
    if current.tzinfo is None:
        current = current.replace(tzinfo=WIB)
    else:
        current = current.astimezone(WIB)
    local_time = current.time().replace(tzinfo=None)
    return local_time >= WORK_START or local_time < WORK_END


def may_start_job(now=None):
    """Do not claim a new production job outside the operating window."""
    return is_production_window(now)
