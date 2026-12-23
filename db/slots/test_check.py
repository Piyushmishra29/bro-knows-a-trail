"""python3 db/slots/test_check.py"""
import datetime as dt, os, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check as c
c.PAUSE = 0
c.time.sleep = lambda s: None


def card(n, when="06:00 AM TO 11:00 AM", cls=" active mb-3"):
    return f'<div class="card slot_card{cls}"><div class="slot_text ms-4">&nbsp;&nbsp;{when}</div><div class="available_text ms-4">\n   &nbsp;{n} ಲಭ್ಯವಿದೆ</div></div>'


class Reading(unittest.TestCase):
    def test_open_full_and_two_slots(self):
        self.assertEqual(c.parse_slots(card("92/300")), [{"time": "6 to 11 am", "left": 92, "total": 300}])
        self.assertEqual(c.parse_slots(card("0/150", cls=" active mb-3 disabled-card"))[0]["left"], 0)
        self.assertEqual(c.summary(c.parse_slots(card("5/50") + card("7/50", "12:30 PM TO 02:00 PM"))), (12, 100))

    def test_template_in_script_is_ignored(self):
        page = card("92/300") + "<script>x = `" + card("${s.left}/${s.total}") + "`</script>"
        self.assertEqual(len(c.parse_slots(page)), 1)

    def test_unknown_page_is_an_error_not_zero(self):
        for page in ("", "<p>Server busy</p>", card("--")):
            with self.assertRaises(c.Odd): c.parse_slots(page)

    def test_times(self):
        self.assertEqual(c.clock("&nbsp;06:00 A.M TO 11.00A.M"), "6 to 11 am")
        self.assertEqual(c.clock("11:30 AM to 02:00 PM"), "11:30 am to 2 pm")

    def test_facts(self):
        self.assertEqual(c.parse_facts("<b>ದೂರ</b> 18 ಕಿ.ಮೀ <b>ಅವಧಿ</b> 08 ಗಂಟೆಗಳು <b>ಚಾರಣದ ಕಠಿಣತೆ</b> ಸಾಹಸಮಯ x"), {"km": 18, "hours": 8, "grade": "Adventurous"})

    def test_clock_slots(self):
        at = lambda h, m: dt.datetime(2026, 12, 23, h, m, tzinfo=c.IST)
        self.assertEqual(c.next_run(at(3, 4)).hour, 3)
        self.assertEqual(c.next_run(at(3, 5)).hour, 6)
        self.assertEqual(c.next_run(at(23, 50)).day, 24)


class Fake:
    mode = "ok"
    def districts(self): return ["1"]
    def treks(self, d): return [("9", "Hill")]
    def closed(self, d, t): return {(dt.datetime.now(c.IST).date() + dt.timedelta(1)).strftime("%d-%m-%Y")}
    def day(self, d, t, date):
        n = (date - dt.datetime.now(c.IST).date()).days
        if self.mode == "down" or (self.mode == "one" and n == 5): raise urllib.error.URLError("down")
        return (None, "") if n == 2 else ([{"time": "6 to 11 am", "left": 40, "total": 100}], "")


class Checking(unittest.TestCase):
    def setUp(self): c.Portal = Fake; Fake.mode = "ok"
    def day(self, n): return (dt.datetime.now(c.IST).date() + dt.timedelta(n)).isoformat()

    def test_closed_is_not_full(self):
        days = c.check(None, lambda m: 0)["treks"][0]["days"]
        self.assertEqual(len(days), 30)
        for n in (1, 2): self.assertTrue(days[self.day(n)]["closed"]); self.assertNotIn("left", days[self.day(n)])
        self.assertEqual(days[self.day(3)]["left"], 40)

    def test_failed_lookup_keeps_old_number_and_time(self):
        old = c.check(None, lambda m: 0); old["treks"][0]["days"][self.day(5)] = {"left": 7, "total": 100, "at": 1}
        Fake.mode = "one"
        new = c.check(old, lambda m: 0)
        self.assertEqual(new["treks"][0]["days"][self.day(5)], {"left": 7, "total": 100, "at": 1})
        self.assertEqual(new["treks"][0]["days"][self.day(6)]["was"], 40)
        self.assertEqual(new["failed"], 1)

    def test_portal_down_raises(self):
        Fake.mode = "down"
        with self.assertRaises(c.Odd): c.check(None, lambda m: 0)



class Pause(unittest.TestCase):
    def test_paused_file_takes_numbers_down(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "slots.json")
            c.save(f, {"checked": 5, "treks": [{"id": "1"}]})
            self.assertFalse(c.paused(d, lambda m: 0))
            self.assertEqual(len(c.load(f)["treks"]), 1)
            open(os.path.join(d, "PAUSED"), "w").close()
            self.assertTrue(c.paused(d, lambda m: 0))
            self.assertEqual(c.load(f), {"paused": 1, "checked": 0, "treks": []})

    def test_check_runs_at_once_when_pause_ends(self):
        with tempfile.TemporaryDirectory() as d:
            flag, naps = os.path.join(d, "PAUSED"), []
            open(flag, "w").close()
            real, c.time.sleep = c.time.sleep, lambda s: (naps.append(s), os.path.exists(flag) and os.remove(flag))
            try: c.rest(d, dt.datetime.now(c.IST) + dt.timedelta(hours=3), lambda m: 0)
            finally: c.time.sleep = real
            self.assertEqual(naps, [60])


if __name__ == "__main__": unittest.main()
