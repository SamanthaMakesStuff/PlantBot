"""A nudge to their human's phone when they have written to them, through ntfy (https://ntfy.sh).

Only a fixed sentence is ever sent ("<name> has something to say."): never their words, never anything from their
memory, and nothing the model wrote. Their message itself stays on the Pi, on their private page.

Settings (in .env): NTFY_TOPIC (a long name only you know; it works like a password, and the same name goes in
the ntfy app on your phone; empty means no notifications), NTFY_SERVER (default https://ntfy.sh).
"""
from __future__ import annotations

import re
import urllib.request

TOPIC_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class NotifyError(Exception):
    pass


def make_notifier(topic: str, server: str = "https://ntfy.sh"):
    """A function that sends the nudge, or None when notifications aren't set up (or the settings are wrong)."""
    topic, server = (topic or "").strip(), (server or "https://ntfy.sh").strip().rstrip("/")
    if not topic or not TOPIC_RE.match(topic) or not re.match(r"^https?://[A-Za-z0-9.:-]+(/[\w./-]*)?$", server):
        return None

    def notify(name: str) -> None:
        name = re.sub(r"[^A-Za-z0-9 '-]", "", name)[:40] or "Your plant"  # their name goes in a header: keep it plain
        req = urllib.request.Request(f"{server}/{topic}", data=f"{name} has something to say.".encode("utf-8"),
                                     headers={"Title": name, "Tags": "seedling"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                resp.read(200)
        except Exception as e:
            raise NotifyError(str(e)) from e
    return notify
