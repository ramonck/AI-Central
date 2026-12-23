"""Pay-per-use spending and its monthly cap."""
from datetime import datetime

from core import TZ, one, setting

def month():
    return datetime.now(TZ).strftime("%Y-%m")


def spent():
    row = one("SELECT dollars FROM spending WHERE month=?", month())
    return row["dollars"] if row else 0.0


def cap():
    return float(setting("cap", "5"))
