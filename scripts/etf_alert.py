"""Daily ETF model signals. Uses public closing prices only, no account access."""
import concurrent.futures
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal as D
import json
import math
from pathlib import Path
from statistics import median, stdev
import sys
import time as timer
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from update_cn_data import Tables, actions, quote_map

UTC = timezone.utc
BJ = timezone(timedelta(hours=8))
NY = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parents[1]
CN_START = "2026-12-24"
US_START = "2026-12-14"
LABEL = {"us": "美股 V3.1", "cn": "A股四资产"}
# Exchange closures from SSE and Nasdaq. See BARK.md for coverage and maintenance.
CLOSED = {
    "cn": set("20270101 20270205 20270208 20270209 20270210 20270211 20270212 20270405 20270503 20270504 20270505 20270609 20270915 20271001 20271004 20271005 20271006 20271007".split()),
    "us": set("20261126 20261225 20270101 20270118 20270215 20270326 20270531 20270618 20270705 20270906 20271125 20271224".split())
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def session(market, day):
    check(date(2026, 11, 1) <= day <= date(2027, 12, 31), "交易日历需要更新")
    return day.weekday() < 5 and day.strftime("%Y%m%d") not in CLOSED[market]


def sessions(market, start, end):
    d = date.fromisoformat(start)
    out = []
    while d <= end:
        if session(market, d):
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def scheduled_day(market, now):
    bj = now.astimezone(BJ)
    day = bj.date() if market == "cn" else bj.date() - timedelta(days=1)
    if not session(market, day):
        return None
    if market == "us":
        early = day.isoformat() in ("2026-11-27", "2026-12-24", "2027-11-26")
        close = datetime.combine(day, time(13 if early else 16), NY)
    else:
        close = datetime.combine(day, time(15), BJ)
    check(now >= close + timedelta(minutes=15), "交易尚未结束")
    return day


def get(url, referer="https://finance.sina.com.cn/"):
    req = Request(url, headers={"User-Agent": "Mozilla/5.0", "Referer": referer})
    with urlopen(req, timeout=10) as r:
        return r.read()


def price(v):
    p = float(v)
    check(math.isfinite(p) and p > 0, "收盘价格缺失")
    return p


def cn_backup(code, day):
    end = day.isoformat()
    if code == "518880":
        # Gold needs only a closing quote. Match two dated feeds.
        row = get("https://hq.sinajs.cn/list=sh518880").decode("gbk").split('"')[1].split(",")
        value = quote_map(get("https://qt.gtimg.cn/q=sh518880", "https://gu.qq.com/"))[code]
        stamp = value["time"]
        check(row[30] == end and row[31] >= "15:00:00" and stamp[:8] == day.strftime("%Y%m%d")
              and stamp[8:] >= "150000" and price(row[3]) == price(value["close"]), "黄金收盘待核实")
        return {end:D(row[3])}, None
    data = json.loads((ROOT/"docs/data/cn_market_data.json").read_bytes())
    check(data["quoteDate"] == end and data["confirmedClose"] is True and
          data["quality"]["closeCrossCheck"] == "sina_tencent_matched_all_three" and
          data["quality"]["corporateActions"] == "eastmoney_fhsp", "工作台快照日期或来源不符")
    asset = data["assets"][code]
    quotes = {k:D(str(price(v))) for k,v in zip(asset["dates"],asset["close"],strict=True)
              if k >= "2026-06-01"}
    needed = sessions("cn",CN_START,day)
    check(sorted(quotes)[-len(needed):] == needed, "快照日线不连续")
    return quotes, asset["actions"]


def cn_quotes(code, day):
    try:
        return cn_live(code, day)
    except (OSError, json.JSONDecodeError) as exc:
        print("Checking dated backup:",code,type(exc).__name__,flush=True)
        return cn_backup(code,day)


def cn_live(code, day):
    symbol = ("sz" if code == "159915" else "sh") + code
    end = day.isoformat()
    base = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
    bars = json.loads(get(f"{base}?symbol={symbol}&scale=240&ma=no&datalen=4000"))
    quotes = {r["day"]: D(str(price(r["close"]))) for r in bars
              if "2026-06-01" <= r["day"] <= end and float(r["volume"]) > 0}
    needed = sessions("cn", CN_START, day)
    check(sorted(quotes)[-len(needed):] == needed, code + " 日线不连续")
    try:
        packet = json.loads(get("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
                                f"?param={symbol},day,,{end},640,", "https://gu.qq.com/"))
        other = {r[0]: D(r[2]) for r in packet["data"][symbol]["day"] if float(r[5]) > 0}
        comparison = {k: other[k] for k in needed[-2:]}
    except Exception:
        close, prior, stamp = quote_map(get("https://qt.gtimg.cn/q=" + symbol, "https://gu.qq.com/"))[code].values()
        check(stamp[:8] == day.strftime("%Y%m%d") and stamp[8:] >= "150000", "腾讯收盘时间未确认")
        comparison = dict(zip(needed[-2:], [D(str(prior)), D(str(close))]))
    check(all(quotes[k] == v for k, v in comparison.items()), code + " 双源价格不符")
    if code not in ("512890", "159915"):
        return quotes, None
    parser = Tables()
    parser.feed(get(f"https://fundf10.eastmoney.com/fhsp_{code}.html",
                    "https://fund.eastmoney.com/").decode("utf8"))
    return quotes, actions(parser.tables)


def cn_levels(quotes, events):
    levels = {}
    last = None
    for dt, p in sorted(quotes.items()):
        if last is None:
            value = p
        else:
            split = math.prod(D(str(s["ratio"])) for s in events["splits"] if last < s["date"] <= dt)
            cash = sum(D(str(s["cashPerShare"])) for s in events["dividends"] if last < s["exDate"] <= dt)
            check(split == 1 or not cash, "同日分拆与分红待核实")
            if split != 1 or cash:
                factor *= (p * split + cash) / p
            value = p * factor
        if last is None:
            factor = D(1)
        levels[dt] = value
        last = dt
    return levels


def cn_weights(red, growth):
    return f"红利{51*red}% 创业板{34*growth}% 黄金15% 国债{85-51*red-34*growth}%"


def cn_report(day, prices):
    red, growth = True, False
    r, g = [cn_levels(*prices[c]) for c in ("512890", "159915")]
    month = {}
    for k in sorted(r):
        month[k[:7]] = r[k]
    dates = sessions("cn", CN_START, day)
    check(len(dates) >= 2, "日期早于模型起点")
    for k in dates:
        before = cn_weights(red, growth)
        done = [v for m, v in month.items() if m < k[:7]][-6:]
        series = [v for dt, v in g.items() if dt <= k][-30:]
        check(len(done) == 6 and len(series) == 30, "均线样本不足")
        means = [sum(done[-n:]) / n for n in (3, 4, 6)]
        buy, sell = median(means)*D(".97"), max(means)*D("1.06")
        ma = sum(series)/30
        if k == CN_START:
            check(abs(ma - D("2.3493")) < D(".000001") and abs(buy - D("1.18146")) < D(".000001"), "历史锚点不符")
            continue
        red = r[k] <= sell if red else r[k] < buy
        growth = g[k] >= ma*D("1.01") if growth else g[k] > ma*D("1.04")
    after = cn_weights(red, growth)
    raw = [prices[c][0][k] for c in ("512890", "159915", "518880", "511260")]
    rb = (sell if red else buy) * raw[0] / r[k]
    ma *= raw[1] / g[k]
    gb = ma*(D("1.01") if growth else D("1.04"))
    details = (f"红利 {raw[0]:.3f} {'退出>' if red else '入场<'}{rb:.5f}\n"
               f"创业板 {raw[1]:.3f} {'退出<' if growth else '入场>'}{gb:.5f} · MA30 {ma:.5f}\n"
               f"黄金 {raw[2]:.3f} 国债 {raw[3]:.3f}")
    nxt = day + timedelta(days=1)
    while nxt.year <= 2027 and not session("cn", nxt):
        nxt += timedelta(days=1)
    if nxt.month != day.month:
        details += "\n月末核对黄金实际权重是否超出12%–18%"
    return message("cn", k, before, after, details)


def us_quotes(symbol, day, with_bars=False):
    start = date(2026, 11, 9)
    def midnight(d):
        return int(datetime.combine(d, time(), UTC).timestamp())
    def iso(ts):
        return datetime.fromtimestamp(ts, NY).date().isoformat()
    dates = sessions("us", start.isoformat(), day)
    for host in ("query1", "query2"):
        try:
            url = (f"https://{host}.finance.yahoo.com/v8/finance/chart/{symbol}?period1={midnight(start)}"
                   f"&period2={midnight(day+timedelta(days=1))}&interval=1d&events=div%2Csplits&includePrePost=false")
            r = json.loads(get(url, "https://finance.yahoo.com/"))["chart"]["result"][0]
            meta = r["meta"]
            check(meta["symbol"] == symbol and meta["currency"] == "USD", "行情代码不符")
            q = {iso(t): v for t, v in zip(r["timestamp"], r["indicators"]["quote"][0]["close"], strict=True)}
            stamp = datetime.fromtimestamp(meta["regularMarketTime"], NY)
            if stamp.date() == day and stamp.hour >= (13 if dates[-1] in ("2026-12-24", "2027-11-26") else 16):
                regular = price(meta["regularMarketPrice"])
                if q.get(dates[-1]) is not None:
                    check(abs(regular-q[dates[-1]]) < .011, "常规收盘不符")
                q[dates[-1]] = regular
            quotes = {k: price(q[k]) for k in dates}
            # Yahoo Close incorporates splits only. Convert seed EMA to the same basis.
            factor = math.prod(e["denominator"]/e["numerator"] for e in r.get("events", {}).get("splits", {}).values()
                               if iso(e["date"]) > US_START)
            if with_bars:
                bars = r["indicators"]["quote"][0]
                div = {iso(e["date"]): float(e["amount"]) for e in r.get("events",{}).get("dividends",{}).values()}
                opens = {iso(ts):(price(op),div.get(iso(ts),0.),vol)
                         for ts,op,vol in zip(r["timestamp"],bars["open"],bars["volume"],strict=True)
                         if US_START < iso(ts) <= dates[-1]}
                return quotes, factor, opens
            return quotes, factor
        except Exception:
            if host == "query2":
                raise

TARGET = {"HV": "BIL 50% GLD 25% DBMF 25%", "TRANS": "QQQ 50% GLD 50%",
          "CAUTION": "TQQQ 50% GLD 50%", "FULL": "TQQQ 100%"}


def us_step(state, volatility, ema, age):
    hv, trend, prev, last, count, old_ema = state
    active = volatility >= (.25 if hv else .30)
    bullish = trend
    if not trend and old_ema[0] <= old_ema[1] and ema[0] > ema[1]:
        bullish = True
    elif trend and old_ema[0] >= old_ema[2] and ema[0] < ema[2]:
        bullish = False
    if (trend and not bullish) or (not hv and active):
        last = age
    count = count + 1 if prev == "CAUTION" else 0
    if active:
        target = "HV"
    elif not bullish:
        target = "TRANS"
    elif prev == "CAUTION":
        target = "FULL" if count >= 20 else "CAUTION"
    elif prev == "FULL" or age-last >= 20:
        target = "FULL"
    else:
        target = "CAUTION"
    return active, bullish, target, last, count if target == "CAUTION" else 0, ema


def us_states(day, prices):
    q, fq = prices["QQQ"]
    t, ft = prices["TQQQ"]
    check(abs(q[US_START]/fq-631.80) < .01 and abs(t[US_START]/ft-44.06) < .01, "拆股或锚点待核实")
    ema = [v*ft for v in (46.0292704805184, 48.68723597544564, 52.76742556842806)]
    state = True, False, "HV", -100, 0, ema
    rows = []
    dates = sorted(q)
    start = dates.index(US_START)
    check(start >= 20 and dates[-1] == day.isoformat() and dates == sorted(t) and len(dates)>start+1, "报价日期不符")
    for i in range(start, len(dates)):
        k = dates[i]
        vol = stdev(q[dates[j]]/q[dates[j-1]]-1 for j in range(i-19, i+1))*math.sqrt(252)
        if i == start:
            check(abs(vol-.42020189)<.0001, "QQQ历史波动率不符")
            continue
        before = state[2]
        ema = [e+(t[k]-e)*2/(n+1) for e,n in zip(ema,(5,15,30))]
        state = us_step(state,vol,ema,i-start)
        hv, trend, target, last, count, _ = state
        rows.append(dict(date=k,vol=vol,trend=trend,hv=hv,target=target,before=before,
                         cautionDays=count,ema=ema,eventAge=i-start-last if last>=0 else None))
    return rows


def us_report(day, prices, rows=None):
    rows = rows or us_states(day,prices)
    row = rows[-1]
    k,vol,hv,trend,target,before,count,ema = (row[n] for n in
        ("date","vol","hv","trend","target","before","cautionDays","ema"))
    q,t = prices["QQQ"][0],prices["TQQQ"][0]
    info = (f"QQQ {q[k]:.2f} · 波动率 {vol:.2%} · {'熔断中' if hv else '未熔断'}\n"
            f"TQQQ {t[k]:.2f} · 趋势{'进攻' if trend else '防御'}\n"
            f"EMA 5/15/30 {ema[0]:.2f}/{ema[1]:.2f}/{ema[2]:.2f}")
    if target == "CAUTION":
        info += f"\n谨慎进攻已持有 {count}/20 日"
    elif hv:
        info += "\n波动率低于25%才能解除"
    ancillary = []
    for sym in ("GLD","BIL","DBMF"):
        ancillary.append(f"{sym} {prices[sym][0][k]:.2f}" if sym in prices else sym+"待核实")
    info += f"\n{day} 美东收盘 · 下个常规开盘生效"
    return message("us", k, TARGET[before], TARGET[target], info+"\n"+" ".join(ancillary))


def message(market,k,before,after,details):
    change = before != after
    title = LABEL[market]+" "+k[5:]+("｜调仓信号" if change else "｜无新调仓信号")
    body = (f"原 {before}\n下个交易日目标 {after}" if change else "模型目标 "+after)
    return dict(group="ETF-"+market, level="timeSensitive" if change else "active",
                title=title,body=body+"\n"+details)


def report(market, day):
    if market == "us":
        snapshot = ROOT/"docs/data/us-v31.json"
        if snapshot.exists():
            data=json.loads(snapshot.read_bytes())
            if data.get("quoteDate")==day.isoformat():
                from v31 import verify
                verify(data,day)
                return data["alert"]
    codes = ("512890","159915","518880","511260") if market == "cn" else ("QQQ","TQQQ","GLD","BIL","DBMF")
    prices = {}
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        tasks = {code:pool.submit(cn_quotes if market=="cn" else us_quotes,code,day) for code in codes}
        for code,future in tasks.items():
            try:
                prices[code] = future.result()
            except Exception as exc:
                print(f"{code} unavailable: {type(exc).__name__}",flush=True)
                if code not in ("GLD","BIL","DBMF"):
                    raise
    return (cn_report if market == "cn" else us_report)(day, prices)


def delivery_market(now, requested="auto"):
    # Use wall time at execution, even if a different cron tick was delayed.
    local = now.astimezone(BJ).time()
    current = "cn" if local >= time(16, 30) else "us" if local >= time(8) else None
    if current and requested in ("auto", current):
        return current
    return None


def gate(now, market, seen):
    day = scheduled_day(market, now)
    if not day:
        print(f"Closed session: {market}, no delivery.")
        return {}
    prefix = f"bark-{market}-{day}-"
    if seen(prefix+"signal"):
        print(f"Already accepted: {market} {day}. Skipping.")
        return {}
    return {"market":market, "day":day.isoformat(), "warned":"yes" if seen(prefix+"error") else "no"}


def receipt_exists(name):
    from os import environ
    api = "https://api.github.com/repos/" + environ["GITHUB_REPOSITORY"] + "/actions/artifacts?name=" + name
    req = Request(api, headers={"Authorization":"Bearer "+environ["GH_TOKEN"], "Accept":"application/vnd.github+json"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=15) as resp:
                result = json.load(resp)
            rows = result["artifacts"]
            check(isinstance(rows, list) and len(rows) == result["total_count"], "回执不完整")
            return any(r["name"] == name and not r["expired"] for r in rows)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            if attempt == 2:
                raise RuntimeError("Receipt lookup unavailable. No push attempted.") from None
            print("Retrying receipt lookup:", type(exc).__name__, flush=True)
            timer.sleep(3 * (attempt+1))


def check_delivery(now, requested, seen):
    market = delivery_market(now, requested)
    if not market:
        print("Outside delivery window. Skipping.")
        return {}
    return gate(now, market, seen)


def output(pairs):
    from os import environ
    with open(environ["GITHUB_OUTPUT"], "a", encoding="utf8") as stream:
        for k,v in pairs.items():
            print(f"{k}={v}", file=stream)


def prepare(market, day):
    for attempt in range(2):
        try:
            return "signal", report(market, day)
        except Exception as exc:
            print("Quote validation failed:", market, day, type(exc).__name__, flush=True)
            if not attempt:
                timer.sleep(12)
    return "error", dict(group="ETF-"+market,level="active",title=LABEL[market]+"｜数据待核实",
                         body=f"{day} 正式收盘或历史数据校验未通过，暂停生成调仓结论。请检查 Actions。")


def preview(now):
    # No credentials. Only use completed regular-market sessions.
    failed = []
    for market in ("cn","us"):
        bj = now.astimezone(BJ)
        day = bj.date()-timedelta(days=int(market=="us" or bj.hour<16))
        if market=="us" and bj.hour<6:
            day -= timedelta(days=1)
        while not session(market,day):
            day -= timedelta(days=1)
        try:
            kind, data = prepare(market,day)
            check(kind == "signal","无法验证收盘")
            print("validated",market,day,data["body"],flush=True)
        except Exception as exc:
            print("preview failed",market,type(exc).__name__,str(exc)[:90])
            failed.append(market)
    if failed:
        raise SystemExit("Unverified: "+", ".join(failed))


if __name__ == "__main__":
    import os
    now = datetime.now(UTC)
    if sys.argv[1] == "gate":
        output(check_delivery(now, os.environ["MARKET"], receipt_exists))
    elif sys.argv[1] == "preview":
        preview(now)
    elif sys.argv[1] == "report":
        market, day = sys.argv[2], date.fromisoformat(sys.argv[3])
        check(delivery_market(now, market) == market and scheduled_day(market, now) == day, "日期或时段变化")
        kind, payload = prepare(market,day)
        check(delivery_market(datetime.now(UTC), market) == market, "推送时段已过")
        if "GITHUB_STEP_SUMMARY" in os.environ:
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as summary:
                print(f"### {payload['title']} · {day}\n", file=summary)
                print(payload["body"].replace("\n","  \n"),file=summary)
                print("\n以上为模型计算结果，推送状态请查看发送步骤。", file=summary)
        Path("alert.json").write_text(json.dumps(payload,ensure_ascii=False),encoding="utf8")
        Path("receipt.txt").write_text(day.isoformat(),encoding="utf8")
        output({"kind":kind})
