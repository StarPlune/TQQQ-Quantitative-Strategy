"""One verified close for the V3.1 cockpit, research tail and Bark."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, date, time, timedelta
from pathlib import Path
import etf_alert as e

CODES = ("TQQQ","QQQ","GLD","BIL","DBMF")
DEST = e.ROOT / "docs/data/us-v31.json"


def cutoff(day):
    early = day.isoformat() in ("2026-11-27", "2026-12-24", "2027-11-26")
    return datetime.combine(day,time(13 if early else 16,15),e.NY)


def completed(now):
    d = now.astimezone(e.NY).date()
    while not e.session("us",d) or now < cutoff(d):
        d -= timedelta(days=1)
    return d


def build(day,now):
    e.check(day == completed(now), "Not latest completed session")
    with ThreadPoolExecutor(5) as pool:
        bars = dict(zip(CODES,pool.map(lambda c:e.us_quotes(c,day,True),CODES)))
    prices = {c:bars[c][:2] for c in CODES}
    states = e.us_states(day,prices)
    tail = []
    prev = e.US_START
    for row in states:
        k = row["date"]
        overnight, intraday = [], []
        for c in CODES:
            close,_,opens = bars[c]
            op,div,volume = opens[k]
            e.check(volume is not None and volume>0 and 0<=div<op,"Unverified regular session "+c+" "+k)
            overnight.append(round(((op+div)/close[prev]-1)*1e9))
            intraday.append(round((close[k]/op-1)*1e9))
        tail.append([k,row["target"],row["vol"],int(row["trend"]),*overnight,*intraday,0])
        prev = k
    nxt = day + timedelta(days=1)
    while nxt.year<=2027 and not e.session("us",nxt):
        nxt += timedelta(days=1)
    latest = states[-1]
    last = day.isoformat()
    e.check(last==latest["date"],"Stale signal")
    prior = sorted(prices["QQQ"][0])[-2]
    quotes = {c:[prices[c][0][prior],prices[c][0][last]] for c in CODES}
    return dict(version="V3.1",quoteDate=last,updatedAt=now.isoformat(),anchor=e.US_START,
                validUntil=cutoff(nxt).isoformat() if nxt.year<=2027 else "2028-01-01T00:00:00-05:00",
                nextOpen=datetime.combine(nxt,time(9,30),e.NY).isoformat() if nxt.year<=2027 else None,
                latest=latest,previousVol=states[-2]["vol"] if len(states)>1 else .4202018937,
                quotes=quotes,tail=tail,alert=e.us_report(day,prices,states))


def verify(data, day):
    e.check(data["quoteDate"]==day.isoformat()==data["latest"]["date"]==data["tail"][-1][0]
            and data["version"]=="V3.1" and data["latest"]["target"]==data["tail"][-1][1]
            and e.TARGET[data["latest"]["target"]] in data["alert"]["body"],"V3.1 inconsistent")
    e.check([r[0] for r in data["tail"]]==e.sessions("us",e.US_START,day)[1:],"Missing days")
    for c in CODES:
        for p in data["quotes"][c]:
            e.price(p)


def main():
    now=datetime.now(e.UTC)
    d=completed(now)
    previous=json.loads(DEST.read_bytes()) if DEST.exists() else None
    current=build(d,now)
    verify(current,d)
    if previous:
        e.check(previous["quoteDate"]<=current["quoteDate"],"Date regression")
    print(current["alert"]["title"],current["alert"]["body"],sep="\n")
    if "--test-message" in sys.argv:
        verify(previous,d)
        e.check(previous["alert"]==current["alert"] and previous["latest"]["target"]==current["latest"]["target"],
                "Refresh published V3.1 before testing")
        payload=dict(current["alert"])
        payload["title"]="【测试】"+payload["title"]
        Path("alert.json").write_text(json.dumps(payload,ensure_ascii=False),encoding="utf8")
    elif not previous or dict(previous,updatedAt="")!=dict(current,updatedAt=""):
        DEST.write_text(json.dumps(current,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")


if __name__=="__main__":
    main()
