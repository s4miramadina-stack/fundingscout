"""Optional Telegram notifications. Reads TG_BOT_TOKEN / TG_CHAT_ID from env."""
import json
import os
import urllib.parse
import urllib.request


def send(text):
    token, chat = os.environ.get("TG_BOT_TOKEN"), os.environ.get("TG_CHAT_ID")
    if not token or not chat:
        return False
    data = urllib.parse.urlencode({"chat_id": chat, "text": text[:4000]}).encode()
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        with urllib.request.urlopen(url, data=data, timeout=15) as r:
            return json.loads(r.read().decode()).get("ok", False)
    except Exception:
        return False
