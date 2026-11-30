"""Refresh completed QQQ/TQQQ sessions without sending account notifications."""
import datetime as dt
import json
import math
import os
from pathlib import Path
import tempfile
import urllib.parse
import urllib.request

DEST = Path(__file__).resolve().parents[1] / "docs/data/market_data.json"
UTC = dt.timezone.utc


def history(symbol, anchor, cutoff):
    def midnight(day):
        return int(dt.datetime.combine(day, dt.time(), UTC).timestamp())

    params = urllib.parse.urlencode({
        "period1": midnight(anchor - dt.timedelta(days=2)),
        "period2": midnight(cutoff + dt.timedelta(days=1)),
        "interval": "1d", "events": "div,splits", "includeAdjustedClose": "true",
    })
    errors = []
    for host in ("query1", "query2"):
        url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{symbol}?{params}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as response:
                result = json.load(response)["chart"]["result"][0]
            if result["meta"]["symbol"] != symbol or result["meta"]["currency"] != "USD":
                raise ValueError("unexpected quote metadata")
            rows = {}
            values = result["indicators"]
            for ts, close, adjusted in zip(result["timestamp"], values["quote"][0]["close"],
                                           values["adjclose"][0]["adjclose"], strict=True):
                day = dt.datetime.fromtimestamp(ts, UTC).date()
                if anchor <= day <= cutoff:
                    if not all(isinstance(v, (int, float)) and math.isfinite(v) and v > 0 for v in (close, adjusted)):
                        raise ValueError(f"incomplete close on {day}")
                    rows[day] = (close, adjusted)
            if anchor not in rows:
                raise ValueError("missing overlap with saved history")
            events = [dt.datetime.fromtimestamp(e["date"], UTC).date()
                      for group in result.get("events", {}).values() for e in group.values()]
            return rows, any(anchor < d <= cutoff for d in events)
        except Exception as exc:
            errors.append(str(exc))
    raise RuntimeError(f"{symbol}: {errors}")


def main():
    now = dt.datetime.now(UTC)
    # 21:15 UTC is past both regular US closing times, including early-close days.
    cutoff = now.date() if now.time() >= dt.time(21, 15) else now.date() - dt.timedelta(days=1)
    data = json.loads(DEST.read_text(encoding="utf-8"))
    anchor = dt.date.fromisoformat(data["dates"][-1])
    quotes = {}
    for symbol in ("QQQ", "TQQQ"):
        rows, event = history(symbol, anchor, cutoff)
        key = symbol.lower()
        if not event and abs(rows[anchor][0] - data[key][-1]) > 0.02:
            raise ValueError(f"{symbol} previous close differs from saved history")
        quotes[symbol] = rows
        if event:
            last_close, last_adjusted = rows[max(rows)]
            factor = rows[anchor][1] * last_close / last_adjusted / data[key][-1]
            for series in ([key, "tqqqLive"] if key == "tqqq" else [key]):
                data[series] = [x * factor if x is not None else None for x in data[series]]
    if quotes["QQQ"].keys() != quotes["TQQQ"].keys():
        raise ValueError("QQQ and TQQQ session dates disagree")
    days = sorted(day for day in quotes["QQQ"] if day > anchor)
    if not days:
        print(f"No newer completed US session in feed. Snapshot: {anchor}")
        return
    for day in days:
        data["dates"].append(day.isoformat())
        for symbol, series in [("QQQ", "qqq"), ("TQQQ", "tqqq"), ("TQQQ", "tqqqLive")]:
            # Anchor the adjusted return series to the latest included raw close.
            rows = quotes[symbol]
            last_close, last_adj = rows[days[-1]]
            price = round(rows[day][1] * last_close / last_adj, 6)
            if series == "qqq" and abs(price / data[series][-1] - 1) > 0.5:
                raise ValueError(f"suspicious QQQ return on {day}")
            data[series].append(price)
    data["updatedAt"] = now.isoformat()
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=DEST.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            json.dump(data, stream, separators=(",", ":"), allow_nan=False)
        except Exception:
            stream.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, DEST)
    finally:
        tmp.unlink(missing_ok=True)
    print(f"US close {days[-1]}: QQQ {data['qqq'][-1]:.2f}, TQQQ {data['tqqq'][-1]:.2f}")


if __name__ == "__main__":
    main()

