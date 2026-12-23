"""The conversation of each task: who said what to whom, shown live on the page."""
import time

from core import sql

# What each AI said to whom. OWNER and CENTRAL can never be AI names, because VALID_NAME refuses them.

OWNER, CENTRAL = "", "*"
MAX_SAID = 2_000


def say(task_id, sender, receiver, kind, text="", model=None, tokens=None, cost=None, seconds=None):
    sql("INSERT INTO messages(task,at,sender,receiver,type,text,model,tokens,cost,seconds) VALUES(?,?,?,?,?,?,?,?,?,?)",
        task_id, time.time(), sender, receiver, kind, str(text or "")[:MAX_SAID], model, tokens, cost, seconds)
