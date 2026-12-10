"""Tests for bin/amazon-helper, with the mailbox faked out. Run: python3 tests/test_helper.py"""

import datetime as dt
import email
import imaplib
import json
import stat
import email.policy
import importlib.machinery
import importlib.util
import os
import re
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.join(HERE, "..", "bin", "amazon-helper")
FIX = os.path.join(HERE, "fixtures")


def load_helper(home=None):
    home = home or tempfile.mkdtemp()
    os.environ["XDG_CACHE_HOME"] = os.path.join(home, "cache")
    os.environ["HOME"] = home
    loader = importlib.machinery.SourceFileLoader("amazon_helper_%d" % id(home), HELPER)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def fixture(name):
    with open(os.path.join(FIX, name + ".eml"), "rb") as f:
        return f.read()


def rewrite(raw, subject=None, sender=None, html_body=None, body=None):
    """A fixture with its subject, sender or body changed."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    if subject is not None:
        del msg["Subject"]
        msg["Subject"] = subject
    if sender is not None:
        del msg["From"]
        msg["From"] = sender
    if body is not None:
        msg.clear_content()
        msg.set_content(body)
    if html_body is not None:
        msg.clear_content()
        msg.set_content(html_body, subtype="html")
    return msg.as_bytes()


H = load_helper()


class ParseMessage(unittest.TestCase):
    def test_parse_ordered(self):
        m = H.parse_message(fixture("ordered"))
        self.assertEqual(m["stage"], "ordered")
        self.assertEqual(m["title"], "Dryzone Silicone Sealant...")
        self.assertTrue(m["fullTitle"].startswith("Dryzone Silicone Sealant White Anti Mould (310ml)"))
        self.assertEqual(m["order"], "202-1111111-1111111")
        self.assertEqual(m["arrival"], "Arriving tomorrow")
        self.assertEqual(m["url"], "https://www.amazon.co.uk/your-orders/order-details?orderID=202-1111111-1111111&ref_=p_btn_fed_veo")
        self.assertEqual(m["shipment"], "")
        self.assertEqual(m["sent"], dt.datetime(2026, 12, 9, 17, 18, 45, tzinfo=dt.timezone.utc))

    def test_parse_dispatched(self):
        m = H.parse_message(fixture("dispatched"))
        self.assertEqual(m["stage"], "dispatched")
        self.assertEqual(m["title"], "Zayejod Silicone Shower...")
        self.assertEqual(m["order"], "202-2222222-2222222")
        self.assertEqual(m["shipment"], "SHIPAAAA1")
        self.assertEqual(m["arrival"], "Arriving tomorrow")

    def test_parse_out_for_delivery(self):
        m = H.parse_message(fixture("out_for_delivery"))
        self.assertEqual(m["stage"], "out_for_delivery")
        self.assertEqual(m["order"], "202-3333333-3333333")
        self.assertEqual(m["shipment"], "SHIPBBBB2")
        self.assertEqual(m["arrival"], "Arriving today 1:15 pm - 4:15 pm")
        self.assertTrue(m["url"].startswith("https://www.amazon.co.uk/progress-tracker/package?"))

    def test_parse_delivered(self):
        m = H.parse_message(fixture("delivered"))
        self.assertEqual(m["stage"], "delivered")
        self.assertEqual(m["title"], "Status 6-Inch White Bayonet...")
        self.assertTrue(m["fullTitle"].startswith("Status 6-Inch White Bayonet (B22)"))
        self.assertEqual(m["order"], "202-3333333-3333333")
        self.assertEqual(m["shipment"], "SHIPBBBB2")
        self.assertEqual(m["arrival"], "Delivered today")

    def test_parse_ignores_non_amazon(self):
        raw = rewrite(fixture("dispatched"), sender='"Amazon.co.uk" <shipment-tracking@amaz0n-deals.com>')
        self.assertIsNone(H.parse_message(raw))

    def test_parse_ignores_other_subjects(self):
        raw = rewrite(fixture("dispatched"), subject="Your Amazon.co.uk order has been cancelled")
        self.assertIsNone(H.parse_message(raw))

    def test_parse_odd_subject(self):
        raw = rewrite(fixture("ordered"), subject="Ordered: ‘Glass paint’ and 2 more items")
        m = H.parse_message(raw)
        self.assertEqual(m["title"], "Glass paint and 2 more items")

    def test_parse_no_order_number(self):
        raw = rewrite(fixture("ordered"), body="Thanks for your order!\nArriving tomorrow\n")
        self.assertIsNone(H.parse_message(raw))

    def test_parse_html_only(self):
        html = (
            "<html><head><style>p{}</style></head><body>"
            "<div>Delivered today</div><div><span>Order #</span> <span>\u202b202-3333333-3333333</span></div>"
            '<a href="https://www.amazon.co.uk/gp/r.html?C=X&amp;U=https%3A%2F%2Fwww.amazon.co.uk%2Fprogress-tracker'
            '%2Fpackage%3ForderId%3D202-3333333-3333333%26shipmentId%3DSHIPBBBB2&amp;H=Y"><span>Track package</span></a>'
            "</body></html>")
        raw = rewrite(fixture("delivered"), html_body=html)
        m = H.parse_message(raw)
        self.assertEqual(m["order"], "202-3333333-3333333")
        self.assertEqual(m["arrival"], "Delivered today")
        self.assertEqual(m["shipment"], "SHIPBBBB2")

    def test_parse_garbage(self):
        self.assertIsNone(H.parse_message(b"not an email at all"))


def london(y, mo, d, h=12, mi=0):
    from zoneinfo import ZoneInfo
    return dt.datetime(y, mo, d, h, mi, tzinfo=ZoneInfo("Europe/London"))


class ResolveArrival(unittest.TestCase):
    SENT = london(2026, 12, 9, 17, 18)

    def check(self, phrase, sent, date, date_end="", window=""):
        self.assertEqual(H.resolve_arrival(phrase, sent), {"date": date, "dateEnd": date_end, "window": window})

    def test_tomorrow(self):
        self.check("Arriving tomorrow", self.SENT, "2026-12-10")

    def test_today_with_window(self):
        self.check("Arriving today 1:15 pm - 4:15 pm", london(2026, 11, 30, 10, 32), "2026-11-30", window="13:15\u201316:15")

    def test_weekday(self):
        self.check("Arriving Friday", self.SENT, "2026-12-11")

    def test_weekday_same_day_means_today(self):
        self.check("Arriving Wednesday", self.SENT, "2026-12-09")

    def test_day_month(self):
        self.check("Arriving 12 December", self.SENT, "2026-12-12")

    def test_range(self):
        self.check("Arriving 12 Dec - 15 Dec", self.SENT, "2026-12-12", date_end="2026-12-15")

    def test_range_over_year_end(self):
        self.check("Arriving 30 Dec - 2 Jan", london(2026, 12, 28), "2026-12-30", date_end="2027-01-02")

    def test_year_end(self):
        self.check("Arriving 2 January", london(2026, 12, 30), "2027-01-02")

    def test_delivered_today(self):
        self.check("Delivered today", london(2026, 11, 30, 14, 31), "2026-11-30")

    def test_late_night_utc_is_next_day_in_london_summer(self):
        sent = dt.datetime(2026, 7, 1, 23, 30, tzinfo=dt.timezone.utc)  # 00:30 BST on 2 July
        self.check("Arriving today", sent, "2026-07-02")

    def test_unknown(self):
        self.check("Something new", self.SENT, "")
        self.check("", self.SENT, "")


def msg(stage, order, shipment="", sent=None, title="Item...", arrival="Arriving tomorrow", url=""):
    return {"stage": stage, "title": title, "fullTitle": title + " full", "order": order,
            "shipment": shipment, "sent": sent or london(2026, 12, 9, 10), "arrival": arrival, "url": url}


class BuildParcels(unittest.TestCase):
    NOW = london(2026, 12, 9, 21)

    def all_fixtures(self):
        names = ["delivered", "ordered", "out_for_delivery", "dispatched"]
        return [H.parse_message(fixture(n)) for n in names]

    def test_merge_progresses_stage(self):
        now = london(2026, 11, 30, 15)
        parcels = H.build_parcels(self.all_fixtures(), now)
        lamp = [p for p in parcels if p["order"] == "202-3333333-3333333"]
        self.assertEqual(len(lamp), 1)
        self.assertEqual(lamp[0]["stage"], "delivered")
        self.assertEqual(lamp[0]["deliveredAt"], "2026-11-30T14:31:22+00:00")
        self.assertEqual(lamp[0]["key"], "202-3333333-3333333|SHIPBBBB2")

    def test_fixtures_on_9_december(self):
        parcels = H.build_parcels(self.all_fixtures(), self.NOW)
        self.assertEqual([p["order"] for p in parcels], ["202-2222222-2222222", "202-1111111-1111111"])
        self.assertEqual(parcels[0]["stage"], "dispatched")
        self.assertEqual(parcels[0]["date"], "2026-12-10")
        self.assertEqual(parcels[1]["stage"], "ordered")

    def test_delivered_out_of_order(self):
        delivered = msg("delivered", "111-1111111-1111111", "S1", sent=london(2026, 12, 9, 14), arrival="Delivered today")
        dispatched = msg("dispatched", "111-1111111-1111111", "S1", sent=london(2026, 12, 9, 15))
        parcels = H.build_parcels([delivered, dispatched], self.NOW)
        self.assertEqual(len(parcels), 1)
        self.assertEqual(parcels[0]["stage"], "delivered")

    def test_same_title_two_orders(self):
        a = msg("dispatched", "111-1111111-1111111", "S1", title="Same...")
        b = msg("dispatched", "222-2222222-2222222", "S2", title="Same...")
        self.assertEqual(len(H.build_parcels([a, b], self.NOW)), 2)

    def test_split_order(self):
        ordered = msg("ordered", "111-1111111-1111111")
        s1 = msg("dispatched", "111-1111111-1111111", "S1")
        s2 = msg("dispatched", "111-1111111-1111111", "S2")
        parcels = H.build_parcels([ordered, s1, s2], self.NOW)
        self.assertEqual(sorted(p["key"] for p in parcels), ["111-1111111-1111111|S1", "111-1111111-1111111|S2"])

    def test_delivered_expires_after_24h(self):
        d = msg("delivered", "111-1111111-1111111", "S1", sent=london(2026, 12, 8, 20), arrival="Delivered today")
        self.assertEqual(H.build_parcels([d], london(2026, 12, 9, 19, 59)) != [], True)
        self.assertEqual(H.build_parcels([d], london(2026, 12, 9, 20, 1)), [])

    def test_old_parcel_dropped_after_30_days(self):
        o = msg("dispatched", "111-1111111-1111111", "S1", sent=london(2026, 11, 1))
        self.assertEqual(H.build_parcels([o], london(2026, 12, 9)), [])

    def test_sort_order(self):
        items = [
            msg("delivered", "1", "a", sent=london(2026, 12, 9, 12), arrival="Delivered today"),
            msg("ordered", "2", arrival="Arriving 15 December"),
            msg("dispatched", "3", "c", arrival="Arriving 12 December"),
            msg("dispatched", "4", "d", arrival=""),
            msg("dispatched", "5", "e", arrival="Arriving tomorrow"),
            msg("out_for_delivery", "6", "f", arrival="Arriving today"),
        ]
        order = [p["order"] for p in H.build_parcels(items, self.NOW)]
        self.assertEqual(order, ["6", "5", "3", "4", "2", "1"])

    def test_fallback_url(self):
        p = H.build_parcels([msg("dispatched", "111-1111111-1111111", "S1")], self.NOW)[0]
        self.assertEqual(p["url"], "https://www.amazon.co.uk/your-orders/order-details?orderID=111-1111111-1111111")

    def test_newest_url_wins(self):
        a = msg("dispatched", "1", "S", sent=london(2026, 12, 9, 9), url="https://a")
        b = msg("out_for_delivery", "1", "S", sent=london(2026, 12, 9, 10), url="")
        self.assertEqual(H.build_parcels([a, b], self.NOW)[0]["url"], "https://a")


class FakeIMAP:
    """Records every call; serves the fixtures as messages 1..4."""

    def __init__(self, messages=None, login_error=None):
        self.calls = []
        self.messages = messages if messages is not None else [
            fixture(n) for n in ("ordered", "dispatched", "out_for_delivery", "delivered")]
        self.login_error = login_error

    def __getattr__(self, name):
        if name in ("store", "copy", "move", "expunge", "append", "uid", "delete"):
            def forbidden(*args, **kw):
                self.calls.append((name, args, kw))
                raise AssertionError("mailbox write: " + name)
            return forbidden
        raise AttributeError(name)

    def login(self, user, password):
        self.calls.append(("login", (user,), {}))
        if self.login_error:
            raise self.login_error
        return "OK", [b"Logged in"]

    def select(self, mailbox="INBOX", readonly=False):
        self.calls.append(("select", (mailbox,), {"readonly": readonly}))
        return "OK", [str(len(self.messages)).encode()]

    def search(self, charset, *criteria):
        self.calls.append(("search", criteria, {}))
        return "OK", [" ".join(str(i + 1) for i in range(len(self.messages))).encode()]

    def fetch(self, ids, spec):
        self.calls.append(("fetch", (ids, spec), {}))
        out = []
        for i in ids.decode().split(","):
            raw = self.messages[int(i) - 1]
            if "HEADER.FIELDS" in spec:
                raw = re.split(rb"\r?\n\r?\n", raw, maxsplit=1)[0] + b"\r\n\r\n"
            out.append((("%s (BODY[] {%d}" % (i, len(raw))).encode(), raw))
            out.append(b")")
        return "OK", out

    def logout(self):
        self.calls.append(("logout", (), {}))
        return "BYE", []


class Commands(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.h = load_helper(self.home)
        self.h._now = lambda: london(2026, 12, 9, 21)
        self.h.read_password = lambda account: "s3cret-pw"
        self.imap = FakeIMAP()
        self.h.connect = lambda host: self.imap

    def run_cmd(self, *argv):
        return self.h.run(list(argv))

    def test_fetch_is_read_only(self):
        self.assertTrue(self.run_cmd("fetch", "--email", "customer@example.com")["ok"])
        names = [c[0] for c in self.imap.calls]
        selects = [c for c in self.imap.calls if c[0] == "select"]
        self.assertTrue(selects and all(c[2]["readonly"] for c in selects))
        fetches = [c for c in self.imap.calls if c[0] == "fetch"]
        self.assertTrue(fetches and all("BODY.PEEK[" in c[1][1] for c in fetches))
        for name in ("store", "copy", "move", "expunge", "append", "uid", "delete"):
            self.assertNotIn(name, names)

    def test_fetch_searches_amazon_since_lookback(self):
        self.run_cmd("fetch", "--email", "customer@example.com", "--days", "30")
        criteria = [c[1] for c in self.imap.calls if c[0] == "search"][0]
        self.assertEqual(criteria, ("SINCE", "09-Nov-2026", "FROM", '"amazon.co.uk"'))

    def test_fetch_outputs_parcels_and_cache(self):
        answer = self.run_cmd("fetch", "--email", "customer@example.com")
        self.assertEqual(answer["account"], "customer@example.com")
        self.assertEqual([p["order"] for p in answer["parcels"]], ["202-2222222-2222222", "202-1111111-1111111"])
        cached = self.run_cmd("cached")
        self.assertEqual(cached["parcels"], answer["parcels"])
        self.assertTrue(cached["stale"])

    def test_fetch_batches(self):
        self.imap.messages = [fixture("ordered")] * 120
        self.run_cmd("fetch", "--email", "customer@example.com")
        bodies = [c for c in self.imap.calls if c[0] == "fetch" and "BODY.PEEK[]" in c[1][1]]
        headers = [c for c in self.imap.calls if c[0] == "fetch" and "HEADER.FIELDS" in c[1][1]]
        self.assertEqual((len(headers), len(bodies)), (3, 3))

    def test_fetch_skips_unreadable_messages(self):
        self.imap.messages = [b"garbage", fixture("dispatched")]
        answer = self.run_cmd("fetch", "--email", "customer@example.com")
        self.assertEqual(len(answer["parcels"]), 1)

    def test_no_password(self):
        self.h.read_password = lambda account: None
        answer = self.run_cmd("fetch", "--email", "customer@example.com")
        self.assertEqual((answer["ok"], answer["error"]), (False, "no_password"))
        self.assertEqual(self.run_cmd("status", "--email", "customer@example.com")["state"], "no_password")

    def test_status_ready(self):
        self.assertEqual(self.run_cmd("status", "--email", "customer@example.com"),
                         {"ok": True, "state": "ready", "account": "customer@example.com"})

    def test_no_email(self):
        answer = self.run_cmd("fetch", "--email", "")
        self.assertEqual((answer["ok"], answer["error"]), (False, "no_email"))

    def test_login_failed(self):
        self.imap.login_error = imaplib.IMAP4.error("AUTHENTICATE failed s3cret-pw")
        answer = self.run_cmd("fetch", "--email", "customer@example.com")
        self.assertEqual(answer["error"], "login_failed")
        self.assertNotIn("s3cret-pw", json.dumps(answer))

    def test_offline(self):
        def boom(host):
            raise OSError("Name or service not known")
        self.h.connect = boom
        answer = self.run_cmd("fetch", "--email", "customer@example.com")
        self.assertEqual(answer["error"], "offline")

    def test_failed_fetch_keeps_cache(self):
        self.run_cmd("fetch", "--email", "customer@example.com")
        self.h.connect = lambda host: (_ for _ in ()).throw(OSError("down"))
        self.run_cmd("fetch", "--email", "customer@example.com")
        self.assertEqual(len(self.run_cmd("cached")["parcels"]), 2)

    def test_cached_without_cache(self):
        answer = self.run_cmd("cached")
        self.assertEqual((answer["ok"], answer["error"]), (False, "no_cache"))

    def test_cache_file_mode_0600(self):
        self.run_cmd("fetch", "--email", "customer@example.com")
        path = os.path.join(self.home, "cache", "qs-amazon-deliveries", "last.json")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)

    def test_unknown_command(self):
        self.assertEqual(self.run_cmd("bogus")["error"], "usage")


class ReviewFixes(unittest.TestCase):
    NOW = london(2026, 12, 9, 21)

    # I1: one odd email must not stop every update.
    def test_minus_zero_date_is_utc(self):
        raw = fixture("dispatched").replace(b"+0000", b"-0000")
        m = H.parse_message(raw)
        self.assertIsNotNone(m["sent"].tzinfo)
        self.assertEqual(len(H.build_parcels([m, H.parse_message(fixture("ordered"))], self.NOW)), 2)

    def test_bad_group_does_not_hide_others(self):
        bad = msg("dispatched", "9", "Z")
        bad["sent"] = None
        good = msg("dispatched", "1", "A")
        self.assertEqual([p["order"] for p in H.build_parcels([bad, good], self.NOW)], ["1"])

    # I2: parcels that stall stop counting.
    def test_overdue_parcel_dropped(self):
        late = msg("dispatched", "1", "A", sent=london(2026, 12, 1), arrival="Arriving tomorrow")  # due 2 Dec
        self.assertEqual(H.build_parcels([late], self.NOW), [])

    def test_slightly_late_parcel_kept(self):
        late = msg("dispatched", "1", "A", sent=london(2026, 12, 5), arrival="Arriving tomorrow")  # due 6 Dec
        self.assertEqual(len(H.build_parcels([late], self.NOW)), 1)

    def test_overdue_range_uses_end(self):
        r = msg("ordered", "1", sent=london(2026, 11, 28), arrival="Arriving 30 Nov - 8 Dec")
        self.assertEqual(len(H.build_parcels([r], self.NOW)), 1)


class EfficientFetch(Commands):
    # I3: bodies only for status emails; cache answers within max-age.
    def test_bodies_only_for_status_emails(self):
        marketing = rewrite(fixture("ordered"), subject="Deals picked for you")
        self.imap.messages = [marketing, fixture("dispatched"), marketing, fixture("ordered")]
        answer = self.run_cmd("fetch", "--email", "customer@example.com")
        self.assertEqual(len(answer["parcels"]), 2)
        body_ids = [c[1][0] for c in self.imap.calls if c[0] == "fetch" and "BODY.PEEK[]" in c[1][1]]
        self.assertEqual(body_ids, [b"2,4"])
        for c in self.imap.calls:
            if c[0] == "fetch":
                self.assertIn("BODY.PEEK[", c[1][1])

    def test_max_age_answers_from_cache(self):
        self.run_cmd("fetch", "--email", "customer@example.com")
        calls = len(self.imap.calls)
        again = self.run_cmd("fetch", "--email", "customer@example.com", "--max-age", "600")
        self.assertEqual(len(self.imap.calls), calls)
        self.assertEqual(len(again["parcels"]), 2)
        self.run_cmd("fetch", "--email", "customer@example.com", "--max-age", "0")
        self.assertGreater(len(self.imap.calls), calls)

    def test_max_age_ignores_other_accounts_cache(self):
        self.run_cmd("fetch", "--email", "customer@example.com")
        calls = len(self.imap.calls)
        self.run_cmd("fetch", "--email", "other@example.com", "--max-age", "600")
        self.assertGreater(len(self.imap.calls), calls)


class Keyring(unittest.TestCase):
    # I4: a keyring that isn't ready is not "no password".
    def tool(self, script):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "secret-tool")
        with open(path, "w") as f:
            f.write("#!/bin/sh\n" + script + "\n")
        os.chmod(path, 0o755)
        h = load_helper()
        h._secret_tool = lambda: path
        return h

    def test_not_found_is_no_password(self):
        h = self.tool("exit 1")
        self.assertIsNone(h.read_password("customer@example.com"))

    def test_found(self):
        h = self.tool("printf 'pw'")
        self.assertEqual(h.read_password("customer@example.com"), "pw")

    def test_keyring_error_is_temporary(self):
        h = self.tool("echo 'Cannot autolaunch D-Bus without X11' >&2; exit 1")
        answer = h.run(["fetch", "--email", "customer@example.com"])
        self.assertEqual(answer["error"], "keyring_unavailable")
        status = h.run(["status", "--email", "customer@example.com"])
        self.assertEqual(status["error"], "keyring_unavailable")


class Notifications(unittest.TestCase):
    """Stage changes since the last check become one desktop notification
    each (several at once: one combined). Ordered never notifies."""

    def setUp(self):
        self.h = load_helper(tempfile.mkdtemp())
        self.clock = [london(2026, 12, 9, 9)]
        self.h._now = lambda: self.clock[0]
        self.h.read_password = lambda account: "pw"
        self.sent = []
        self.h._notify = lambda summary, body, url: self.sent.append((summary, body, url))
        self.inbox = []
        self.h.connect = lambda host: FakeIMAP(list(self.inbox))

    def check(self, *names, notify=True, account="customer@example.com", at=None):
        if at:
            self.clock[0] = at
        self.inbox = [fixture(n) if isinstance(n, str) else n for n in names]
        args = ["fetch", "--email", account] + (["--notify"] if notify else [])
        return self.h.run(args)

    def test_first_check_is_quiet(self):
        self.check("ordered", "dispatched")
        self.assertEqual(self.sent, [])

    def test_dispatched_notifies(self):
        self.check("ordered", at=london(2026, 12, 9, 18))
        self.check("ordered", "dispatched", at=london(2026, 12, 9, 19))
        self.assertEqual(len(self.sent), 1)
        summary, body, url = self.sent[0]
        self.assertEqual(summary, "Dispatched")
        self.assertEqual(body, "Zayejod Silicone Shower... \u00b7 arriving tomorrow")
        self.assertTrue(url.startswith("https://www.amazon.co.uk/"))

    def test_out_for_delivery_and_delivered_notify(self):
        at = london(2026, 11, 30, 9)
        self.check(rewrite(fixture("out_for_delivery"), subject="Dispatched: \u2018Status 6-Inch White Bayonet...\u2019"), at=at)
        self.check("out_for_delivery", at=london(2026, 11, 30, 11))
        self.check("out_for_delivery", "delivered", at=london(2026, 11, 30, 15))
        self.assertEqual([s[0] for s in self.sent], ["Out for delivery", "Delivered"])
        self.assertIn("13:15\u201316:15", self.sent[0][1])
        self.assertIn("delivered at 14:31", self.sent[1][1])

    def test_new_order_is_quiet(self):
        self.check("dispatched", at=london(2026, 12, 9, 18))
        self.check("dispatched", "ordered", at=london(2026, 12, 9, 19))
        self.assertEqual(self.sent, [])

    def test_unchanged_is_quiet(self):
        self.check("ordered", "dispatched")
        self.check("ordered", "dispatched")
        self.assertEqual(self.sent, [])

    def test_setting_off_is_quiet(self):
        self.check("ordered", at=london(2026, 12, 9, 18))
        self.check("ordered", "dispatched", notify=False, at=london(2026, 12, 9, 19))
        self.assertEqual(self.sent, [])

    def test_other_account_is_quiet(self):
        self.check("ordered", account="someone@example.com", at=london(2026, 12, 9, 18))
        self.check("ordered", "dispatched", at=london(2026, 12, 9, 19))
        self.assertEqual(self.sent, [])

    def test_answer_from_cache_is_quiet(self):
        self.check("ordered", at=london(2026, 12, 9, 18))
        self.check("ordered", "dispatched", at=london(2026, 12, 9, 19))
        self.h.run(["fetch", "--email", "customer@example.com", "--notify", "--max-age", "600"])
        self.assertEqual(len(self.sent), 1)

    def test_many_changes_combine(self):
        base = fixture("dispatched")
        def parcel(i, stage):
            raw = base.replace(b"202-2222222-2222222", ("202-2222222-000000%d" % i).encode())
            raw = raw.replace(b"SHIPAAAA1", ("SHIPAAAA%d" % i).encode())
            return raw if stage == "dispatched" else rewrite(raw, subject="Ordered: \u2018Item %d\u2019" % i)
        self.check(*[parcel(i, "ordered") for i in range(4)], at=london(2026, 12, 9, 18))
        self.check(*[parcel(i, "dispatched") for i in range(4)], at=london(2026, 12, 9, 19))
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0][0], "4 Amazon parcel updates")

    def test_notify_failure_does_not_break_fetch(self):
        def boom(*a):
            raise OSError("no notify-send")
        self.h._notify = boom
        self.check("ordered", at=london(2026, 12, 9, 18))
        answer = self.check("ordered", "dispatched", at=london(2026, 12, 9, 19))
        self.assertTrue(answer["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
