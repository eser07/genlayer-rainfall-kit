"""Standard library tests. No internet, keys or external services."""
import datetime as dt
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import build
import make_report
import rainkit as kit
from replay import EVIDENCE, SITE, START, offline_get

URL_A, URL_B = kit.urls(SITE, START)
A, B = offline_get(URL_A)[1], offline_get(URL_B)[1]


def read(a=A, b=B):
    return kit.collect(SITE, START, lambda url: (200, {URL_A: a, URL_B: b}[url]))


def edited(body, old, new):
    if old not in body:
        raise AssertionError("Fixture changed")
    return body.replace(old, new, 1)


class Requests(unittest.TestCase):
    def test_calendar(self):
        for year in range(2001, 2025):
            for month in range(1, 13):
                date = dt.date(year, month, 23)
                for i in range(6):
                    day = date + dt.timedelta(days=i)
                    if day > dt.date(2024, 12, 25):
                        continue
                    expected = [(day + dt.timedelta(days=j)).isoformat() for j in range(7)]
                    self.assertEqual(kit.week(day.isoformat()), expected)

    def test_invalid_date(self):
        for date in (None, "", "2024-01-0", "2023-02-29", "2000-01-01", "2024-12-26",
                     "2024-00-01", "2024-04-31", "2023-01-01&", "2021-01-０１"):
            with self.subTest(date=date), self.assertRaises(kit.DataError):
                kit.week(date)

    def test_fixed_hosts_only(self):
        for site in ("https://localhost", "istanbul&x=4", "ISTANBUL", None):
            with self.assertRaises(kit.DataError):
                kit.collect(site, START, lambda _: self.fail("unexpected I/O"))

    def test_negative_coordinates_and_year_crossing(self):
        a, b = kit.urls("sao_paulo", "2023-12-29")
        self.assertIn("latitude=-23.55&longitude=-46.63", a)
        self.assertIn("end=20240104", b)
        self.assertIn("time-standard=UTC", b)
        self.assertIn("timezone=GMT", a)

    def test_no_live_io_by_default(self):
        with patch("urllib.request.build_opener", side_effect=AssertionError):
            self.assertEqual(read(), kit.collect(SITE, START, offline_get))
            with self.assertRaises(ValueError):
                offline_get(kit.urls("ankara", START)[0])


class Adapters(unittest.TestCase):
    def test_saved_inputs_and_expected_report(self):
        result = kit.summarize(SITE, START, read())
        self.assertEqual(result, json.loads((EVIDENCE / "report.json").read_bytes()))
        self.assertEqual([d["date"] for d in result["days"] if d["decision"] == "disagree"],
                         ["2024-01-04", "2024-01-07"])

    def test_provider_timing_and_format(self):
        changed = edited(A, b'"generationtime_ms":', b'"unused":17,"generationtime_ms":')
        other = json.dumps(json.loads(B), sort_keys=True, indent=3).encode()
        self.assertEqual(read(), read(changed, other))

    def test_reading_changes_even_if_decision_does_not(self):
        self.assertNotEqual(read(), read(b=edited(B, b"6.77", b"6.78")))

    def test_malformed_body(self):
        for raw in (None, "", b"", b'\xff', b'{', b'null', b'[]', b'{"a":1,"a":2}',
                    b'{"inf":NaN}', b'[' * 1200 + b']' * 1200, b' ' * (kit.BODY_LIMIT+1) + A):
            with self.assertRaises(kit.DataError):
                read(a=raw)

    def test_http_failure_not_dry(self):
        calls = []
        def unavailable(url):
            calls.append(url)
            return 429, A
        with self.assertRaises(kit.DataError):
            kit.collect(SITE, START, unavailable)
        self.assertEqual(calls, [URL_A])

    def test_unacceptable_numbers(self):
        for token in (b"-999", b"null", b'"7.60"', b"true", b"7.601", b"1e2", b"3001", b"NaN"):
            with self.subTest(token=token), self.assertRaises(kit.DataError):
                read(a=edited(A, b"7.60", token))

    def test_exact_centimillimetres(self):
        self.assertEqual(json.loads(read())[2], [70, 760, 110, 690, 60, 0, 320])
        self.assertEqual(json.loads(read())[3], [3, 677, 103, 145, 38, 6, 1325])
        self.assertEqual(read(a=edited(A, b"7.60", b"7.600")), read())

    def test_open_archive_rejections(self):
        for orig, bad in [(b'"mm"', b'"inch"'), (b'"GMT"', b'"local"'),
                          (b'"utc_offset_seconds":0', b'"utc_offset_seconds":3600'),
                          (b"2024-01-01", b"2024-01-02"), (b"0.70,", b""),
                          (b'"latitude":41.0', b'"latitude":41.310001')]:
            with self.subTest(orig=orig), self.assertRaises(kit.DataError):
                read(a=edited(A, orig, bad))

    def test_grid_boundary_inclusive(self):
        self.assertEqual(read(a=edited(A, b'"latitude":41.0', b'"latitude":41.31')), read())

    def test_power_metadata(self):
        for orig, bad in [(b'"UTC"', b'"LST"'), (b'"mm/day"', b'"cm/day"'),
                          (b'"MERRA2"', b'"other"'), (b"28.98", b"28.97"),
                          (b"20240107", b"20240108"), (b"6.77", b"-999.0"),
                          (b"-999.0", b"6.77"), (b'"20240101":', b'"20240102":')]:
            with self.subTest(orig=orig), self.assertRaises(kit.DataError):
                read(b=edited(B, orig, bad))


class Decisions(unittest.TestCase):
    def test_threshold_inclusive(self):
        obs = json.loads(read())
        obs[2][:4] = [500, 499, 499, 500]
        obs[3][:4] = [500, 499, 500, 499]
        report = kit.summarize(SITE, START, json.dumps(obs, separators=(",", ":")))
        self.assertEqual([day["decision"] for day in report["days"][:4]],
                         ["both_at_or_above", "both_below", "disagree", "disagree"])

    def test_scope(self):
        for site, start in (("berlin", START), (SITE, "2024-01-02")):
            with self.assertRaises(kit.DataError):
                kit.summarize(site, start, read())

    def test_threshold_bounds(self):
        report = kit.summarize(SITE, START, read())
        for val in (True, -1, 0, 0.1, "1", 300001):
            with self.assertRaises(kit.DataError):
                kit.summarize(SITE, START, read(), val)
            with self.assertRaises(ValueError):
                make_report.render(dict(report, threshold_cmm=val))

    def test_no_unchecked_observation(self):
        for data in ("", "NaN", read() + " ", "[]", read().replace("760", "true"),
                     read().replace("760", "-1"), read().replace("760,", "")):
            with self.assertRaises(kit.DataError):
                kit.summarize(SITE, START, data)

    def test_html_agrees(self):
        report = kit.summarize(SITE, START, read())
        self.assertEqual(make_report.render(report), (EVIDENCE / "report.html").read_text(encoding="utf-8"))
        report["days"][3]["decision"] = "both_below"
        with self.assertRaises(ValueError):
            make_report.render(report)

    def test_published_bundle(self):
        path = Path(__file__).with_name("RainWeek.py")
        self.assertEqual(path.read_text(encoding="utf-8"), build.bundle())
        compile(build.bundle(), str(path), "exec")


if __name__ == "__main__":
    unittest.main()
