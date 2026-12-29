"""One-way Bark delivery. Only this step gets the device key."""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

URL = "https://starplune.github.io/TQQQ-Quantitative-Strategy/"
TEST = {"title": "量化工作台｜测试通知", "body": "GitHub Actions → Bark 通道测试。此消息不含交易信号。点击打开工作台。",
        "group": "ETF-test", "level": "active"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def rejection(data):
    # Never echo free-form server errors. They can include device identifiers.
    detail = str(data).lower()
    if "device key is empty" in detail:
        return "device key not parsed"
    if "failed to get device token" in detail:
        return "device token lookup failed"
    if "not found" in detail or "not exist" in detail or "not registered" in detail:
        return "device not registered"
    if "device" in detail or "key" in detail or "token" in detail:
        return "device registration/key"
    if "encrypt" in detail or "cipher" in detail:
        return "encryption required"
    if "limit" in detail:
        return "rate limited"
    return "service error"


def deliver(payload):
    key = os.environ.get("BARK_KEY", "").strip()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{8,128}", key):
        raise SystemExit("BARK_KEY missing or invalid. Store the device key only.")
    fields = {k: payload[k] for k in ("title", "body", "level", "group")}
    body = json.dumps(dict(fields, device_key=key, url=URL+("#cockpit/cn" if fields["group"]=="ETF-cn" else "#cockpit/us")), ensure_ascii=False).encode()
    req = urllib.request.Request("https://api.day.app/push", data=body,
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": "ETF-Bark-Notifier/1.0", "Accept": "application/json"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as res:
            reply = json.load(res)
            ok = res.status == 200 and reply.get("code") == 200
    except urllib.error.HTTPError as exc:
        try:
            category = rejection(json.load(exc))
        except Exception:
            category = "non-JSON response"
        raise SystemExit(f"Bark rejected HTTP {exc.code}: {category}") from None
    except Exception as exc:
        # Do not leak request contents, private headers or the server response.
        raise SystemExit("Bark delivery unconfirmed: " + type(exc).__name__) from None
    if not ok:
        raise SystemExit("Bark rejected: " + rejection(reply))
    print("Bark accepted notification (HTTP 200, code 200).")


if __name__ == "__main__":
    deliver(TEST if sys.argv[1] == "test" else json.loads(Path(sys.argv[1]).read_bytes()))
