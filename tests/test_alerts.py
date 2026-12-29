from datetime import date, datetime
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import update_cn_data as cn
import etf_alert as a
import bark_send as b


class Alerts(unittest.TestCase):
    def test_calendar(self):
        self.assertIsNone(a.scheduled_day("us",datetime(2026,12,26,8,tzinfo=a.BJ)))
        self.assertIsNone(a.scheduled_day("cn",datetime(2027,2,10,17,tzinfo=a.BJ)))
        self.assertEqual(a.scheduled_day("us",datetime(2026,12,29,8,tzinfo=a.BJ)),date(2026,12,28))
        with self.assertRaises(ValueError):
            a.scheduled_day("cn",datetime(2026,12,29,14,tzinfo=a.BJ))

    def test_receipt(self):
        now = datetime(2026,12,29,17,15,tzinfo=a.BJ)
        self.assertEqual(a.gate(now,"cn",lambda k:k=="bark-cn-2026-12-29-signal"),{})
        self.assertEqual(a.gate(now,"cn",lambda k:k.endswith("-error"))["warned"],"yes")
        self.assertEqual(a.gate(now,"cn",lambda k:False)["warned"],"no")

    def test_trend_through_halt(self):
        state = False,False,"TRANS",-100,0,[8,9,10]
        state = a.us_step(state,.30,[8,9,10],1)
        self.assertEqual(state[:4],(True,False,"HV",1))
        state = a.us_step(state,.25,[11,9,10],2)
        self.assertEqual(state[:3],(True,True,"HV"))
        for i in range(3,23):
            state = a.us_step(state,.249,[11,9,10],i)
            self.assertEqual(state[2:5],("CAUTION",1,i-3))
        state = a.us_step(state,.29,[11,9,10],23)
        self.assertEqual(state[2],"FULL")
        self.assertEqual(a.us_step(state,.20,[8,9,10],24)[2:4],("TRANS",24))

    def test_cn_anchor(self):
        assets = json.loads((a.ROOT/"docs/data/cn_market_data.json").read_bytes())["assets"]
        data = {}
        for code,asset in assets.items():
            closes = {d:a.D(str(v)) for d,v in zip(asset["dates"],asset["close"])
                      if "2026-06-01" <= d <= "2026-12-28"}
            data[code] = closes, asset["actions"]
        data["518880"] = {"2026-12-28":a.D("7.372")}, None
        result = a.cn_report(date(2026,12,28),data)
        self.assertIn("无新调仓信号",result["title"])
        self.assertIn(a.cn_weights(True,False),result["body"])
        self.assertIn("2.33743",result["body"])
        data["159915"][0]["2026-12-28"]=a.D("2.55")
        self.assertEqual(a.cn_report(date(2026,12,28),data)["level"],"timeSensitive")

    def test_backup_date(self):
        with self.assertRaises(ValueError):
            a.cn_backup("512890",date(2026,12,23))
        with patch.object(a,"cn_live",side_effect=ValueError("conflict")),patch.object(a,"cn_backup") as backup:
            with self.assertRaises(ValueError):
                a.cn_quotes("512890",date(2026,12,28))
            backup.assert_not_called()

    def test_stale_data(self):
        with patch.object(a,"report",side_effect=ValueError),patch.object(a.timer,"sleep"):
            kind, msg = a.prepare("us",date(2026,12,28))
        self.assertEqual(kind,"error")
        self.assertNotIn("目标",msg["body"])

    def test_redaction(self):
        self.assertNotIn("placeholder",b.rejection({"message":"failed to get device token for placeholder"}))
        with patch.dict(b.os.environ,{"BARK_KEY":"https://example.org/placeholder"}):
            with self.assertRaises(SystemExit):
                b.deliver(b.TEST)

    def test_beijing_windows_and_cross_day(self):
        def when(h, m, d=29):
            return datetime(2026, 12, d, h, m, tzinfo=a.BJ).astimezone(a.UTC)
        never = lambda _: self.fail("unexpected receipt lookup")
        for h, m in [(0, 0), (7, 59)]:
            self.assertFalse(a.check_delivery(when(h, m), "auto", never))
        for h, m in [(8, 0), (16, 29)]:
            self.assertEqual(a.check_delivery(when(h, m), "auto", lambda _: False)["day"], "2026-12-28")
            self.assertFalse(a.check_delivery(when(h, m), "cn", never))
        for h, m in [(16, 30), (23, 59)]:
            self.assertEqual(a.check_delivery(when(h, m), "auto", lambda _: False)["day"], "2026-12-29")
            self.assertFalse(a.check_delivery(when(h, m), "us", never))
        self.assertFalse(a.check_delivery(when(8, 15, 26), "auto", never))
        self.assertFalse(a.check_delivery(when(17, 15, 27), "auto", never))

    def test_workflow_schedule(self):
        import re
        wf = (a.ROOT/".github/workflows/bark.yml").read_text(encoding="utf8")
        ticks = {"1-5": [], "2-6": []}
        for mins, hrs, days in re.findall(r"- cron: '([\d,]+) ([\d,]+) \* \* ([\d-]+)'", wf):
            for h in hrs.split(","):
                for m in mins.split(","):
                    ticks[days].append(f"{int(h)+8:02}:{int(m):02}")
        self.assertEqual(sorted(ticks["1-5"]), "16:30 16:45 17:15 17:45 18:15 19:15".split())
        self.assertEqual(sorted(ticks["2-6"]), "08:00 08:15 08:45 09:15 10:15 11:15".split())
        upstream = (a.ROOT/".github/workflows/cn-daily-update.yml").read_text(encoding="utf8")
        self.assertIn("workflows: ['"+upstream.splitlines()[0].split(": ",1)[1]+"']", wf)

    def test_receipt_lookup_retries_and_fails_closed(self):
        import io, os
        name = "bark-cn-2026-12-29-signal"
        response = {"total_count": 1, "artifacts":[{"name":name, "expired": False}]}
        with patch.dict(os.environ, GITHUB_REPOSITORY="owner/repo", GH_TOKEN="fake"), patch.object(a.timer,"sleep"):
            with patch.object(a,"urlopen",side_effect=[TimeoutError, io.BytesIO(json.dumps(response).encode())]):
                self.assertTrue(a.receipt_exists(name))
            for error in [OSError, lambda *args,**kwargs:io.BytesIO(b'{"total_count":1,"artifacts":[]}')]:
                with patch.object(a,"urlopen",side_effect=error) as fetch:
                    with self.assertRaises(RuntimeError):
                        a.receipt_exists(name)
                    self.assertEqual(fetch.call_count, 3)

    def test_recovery_uses_distinct_receipts(self):
        receipts = set()
        for h,m,expected in [(16,30,"no"),(16,45,"yes"),(17,15,None),(19,15,None)]:
            now = datetime(2026,12,29,h,m,tzinfo=a.BJ)
            result = a.check_delivery(now,"auto",receipts.__contains__)
            self.assertEqual(result.get("warned"),expected)
            if result:
                kind = "error" if expected=="no" else "signal"
                receipts.add(f"bark-cn-2026-12-29-{kind}")

    def test_empty_quote_response_recovers(self):
        rows = b'{"data":{"sh512890":{"day":[["d1"],["d2"]]}}}'
        with patch.object(cn,"fetch",side_effect=[(b"",{}),(rows,{"ok":True})]) as fetch, patch.object(cn.time,"sleep"):
            self.assertEqual(cn.fetch_checked("512890","tencent","day,,end,640,")[0],rows)
            self.assertEqual(fetch.call_args.args[0],"day,,end,60,")
        with patch.object(cn,"fetch",return_value=(b"null",{})),patch.object(cn.time,"sleep"):
            with self.assertRaises(ValueError):
                cn.fetch_checked("512890","sina","url")

    def test_empty_json_uses_only_verified_backup(self):
        with patch.object(a,"cn_live",side_effect=json.JSONDecodeError("empty","",0)):
            with patch.object(a,"cn_backup",return_value="checked") as backup:
                day = date(2026,12,29)
                self.assertEqual(a.cn_quotes("512890",day),"checked")
                backup.assert_called_once_with("512890",day)
