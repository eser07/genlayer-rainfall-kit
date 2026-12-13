"""Default to a no-network replay. An optional live run never changes the evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import urllib.request
import urllib.error

from rainkit import BODY_LIMIT, SITES, collect, summarize, urls

EVIDENCE = Path(__file__).resolve().parent / "evidence"
SITE, START = "istanbul", "2024-01-01"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def live_get(url):
    client = urllib.request.build_opener(NoRedirect)
    with client.open(url, timeout=25) as reply:
        return reply.status, reply.read(BODY_LIMIT + 1)


def offline_get(url):
    manifest = json.loads((EVIDENCE / "sources.json").read_text(encoding="utf-8"))
    for name in ("open_meteo.json", "power.json"):
        source = manifest["files"][name]
        if source["url"] == url:
            raw = (EVIDENCE / name).read_bytes()
            if hashlib.sha256(raw).hexdigest() != source["sha256"]:
                raise ValueError("Changed sample file " + name)
            return 200, raw
    raise ValueError("No fixture for this query. Select the demo week or use --live.")


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--live", action="store_true", help="request both archives over HTTPS")
    arg.add_argument("--site", choices=tuple(SITES), default=SITE)
    arg.add_argument("--start", default=START, help="first day in UTC, YYYY-MM-DD")
    arg.add_argument("--threshold-cmm", type=int, default=500, help="hundredths of a millimetre")
    arg.add_argument("--json", action="store_true")
    args = arg.parse_args()
    if not 1 <= args.threshold_cmm <= 300000:
        arg.error("threshold must be between 1 and 300000")
    get = live_get if args.live else offline_get
    data = collect(args.site, args.start, get)
    report = summarize(args.site, args.start, data, args.threshold_cmm)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("LIVE" if args.live else "REPLAY", args.site, "UTC", "threshold", mm(args.threshold_cmm), "mm")
        print("Date        Open-Meteo  NASA POWER  Decision")
        for day in report["days"]:
            print(f"{day['date']}  {mm(day['open_meteo_cmm']):>10}  {mm(day['nasa_power_cmm']):>10}  {day['decision']}")
        print("Daily mm | Open-Meteo ERA5 (CC BY 4.0) and NASA POWER MERRA-2 | see README")


def mm(n):
    return f"{n // 100}.{n % 100:02d}"


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, urllib.error.URLError) as err:
        print(f"Observation unavailable ({err}). No result produced.", file=sys.stderr)
        sys.exit(1)
