"""One-way Bark delivery. Only this step gets the device key."""
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

URL = "https://starplune.github.io/TQQQ-Quantitative-Strategy/"
TEST = {"title": "量化工作台｜测试通知", "body": "GitHub Actions → Bark 通道测试。此消息不含交易信号。点击打开工作台。",
        "group": "ETF-test", "level": "active"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def deliver(payload):
    key = os.environ.get("BARK_KEY", "").strip()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{8,128}", key):
        raise SystemExit("BARK_KEY missing or invalid. Store the device key only.")
    fields = {k: payload[k] for k in ("title", "body", "level", "group")}
    body = json.dumps(dict(fields, device_key=key, url=URL), ensure_ascii=False).encode()
    req = urllib.request.Request("https://api.day.app/push", data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as res:
            ok = res.status == 200 and json.load(res).get("code") == 200
    except Exception as exc:
        # Do not leak request contents, private headers or the server response.
        raise SystemExit("Bark delivery unconfirmed: " + type(exc).__name__) from None
    if not ok:
        raise SystemExit("Bark rejected the notification. Check the device registration.")
    print("Bark accepted notification (HTTP 200, code 200).")


if __name__ == "__main__":
    deliver(TEST if sys.argv[1] == "test" else json.loads(Path(sys.argv[1]).read_bytes()))
