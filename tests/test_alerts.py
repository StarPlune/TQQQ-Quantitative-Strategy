from datetime import date, datetime
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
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
