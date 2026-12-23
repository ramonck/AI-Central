"""Dollar rate, so that the page can show pay-per-use costs in reais. The providers charge in dollars."""
import json
import threading
import time

from fetch import fetch
from providers import ApiError

# Central Bank of Brazil, series 1: commercial dollar, selling price (PTAX), one value per business day. No key; nothing is sent.
SOURCE = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.1/dados/ultimos/1?formato=json"
latest = None  # the same for everyone: {"brl": reais per dollar, "date": "22/12/2026"}


def rate():
    return latest


def update():
    global latest
    last = json.loads(fetch(SOURCE, timeout=20)[1])[-1]
    brl = float(last["valor"])
    if not 0.5 < brl < 100:
        raise ValueError("implausible rate")
    latest = {"brl": brl, "date": str(last["data"])[:10]}


def keep_updated():
    while True:
        try:
            update()
            pause = 6 * 3600
        except (ApiError, ValueError, KeyError, IndexError, TypeError):
            pause = 900  # the last rate stays
        time.sleep(pause)


def start():
    threading.Thread(target=keep_updated, daemon=True).start()
