"""Seven UTC precipitation totals from two fixed public archives. No I/O on import."""
import json

# Decimal WGS84 strings are also the exact query arguments. No arbitrary URL input.
SITES = {
    "istanbul": ("41.01", "28.98"),
    "ankara": ("39.93", "32.86"),
    "berlin": ("52.52", "13.40"),
    "sao_paulo": ("-23.55", "-46.63"),
}
BODY_LIMIT = 32768
MAX_CMM = 300000  # application guardrail, not a climatological threshold


class DataError(ValueError):
    """A source could not supply the agreed week and units."""


def _require(condition, label):
    if not condition:
        raise DataError(label)


def week(start):
    """Accept an exact ISO date. Bound the full window to 2001 through 2024."""
    _require(isinstance(start, str) and len(start) == 10 and start[4] == start[7] == "-"
             and start.isascii() and start.replace("-", "").isdigit()
             and start.count("-") == 2, "expected YYYY-MM-DD")
    year, month, day = (int(part) for part in start.split("-"))
    _require(2001 <= year <= 2024 and 1 <= month <= 12, "outside archive window")
    dates = []
    for _ in range(7):
        # The selected range excludes Gregorian century exceptions.
        days = (31, 29 if year % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
        _require(year <= 2024 and 1 <= day <= days[month - 1], "invalid archive day")
        dates.append(f"{year:04d}-{month:02d}-{day:02d}")
        day += 1
        if day > days[month - 1]:
            day = 1
            month += 1
            if month == 13:
                month = 1
                year += 1
    return dates


def urls(site, start):
    _require(isinstance(site, str) and site in SITES, "unsupported site")
    lat, lon = SITES[site]
    end = week(start)[-1]
    return (
        f"https://archive-api.open-meteo.com/v1/archive?latitude={lat}&longitude={lon}"
        f"&start_date={start}&end_date={end}&daily=precipitation_sum"
        "&timezone=GMT&models=era5&precipitation_unit=mm",
        "https://power.larc.nasa.gov/api/temporal/daily/point?parameters=PRECTOTCORR"
        f"&community=AG&longitude={lon}&latitude={lat}"
        f"&start={start.replace('-', '')}&end={end.replace('-', '')}&format=JSON&time-standard=UTC",
    )


def _unique(pairs):
    obj = {}
    for key, val in pairs:
        _require(key not in obj, "duplicate field")
        obj[key] = val
    return obj


def _number(token):
    # A tuple distinguishes a JSON number from a quoted string or array.
    return (token,)


def _bad_constant(_):
    raise DataError("non-finite number")


def _decode(raw):
    _require(isinstance(raw, bytes) and 0 < len(raw) <= BODY_LIMIT, "body size or type")
    try:
        return json.loads(raw.decode("utf-8"), parse_int=_number, parse_float=_number,
                          parse_constant=_bad_constant, object_pairs_hook=_unique)
    except (ValueError, RecursionError) as exc:
        raise DataError("invalid JSON") from exc


def _fixed(token, places):
    _require(isinstance(token, tuple), "expected JSON number")
    value = token[0]
    _require(len(value) <= 24 and "e" not in value.lower(), "expected short fixed decimal")
    sign = -1 if value.startswith("-") else 1
    whole, _, frac = value.lstrip("-").partition(".")
    _require(not frac[places:].strip("0"), "unexpected precision")
    return sign * (int(whole) * 10 ** places + int((frac + "0" * places)[:places]))


def _cmm(token):
    n = _fixed(token, 2)
    _require(0 <= n <= MAX_CMM, "missing or out-of-range precipitation")
    return n


def _location(lat, lon, site, tolerance):
    wanted_lat, wanted_lon = SITES[site]
    for raw, wanted in ((lat, wanted_lat), (lon, wanted_lon)):
        expected = int(wanted.replace(".", "")) * 10000
        _require(abs(_fixed(raw, 6) - expected) <= tolerance, "unexpected location")


def _open_meteo(doc, site, dates):
    _require(_fixed(doc["utc_offset_seconds"], 2) == 0 and doc["timezone"] in ("GMT", "UTC"),
             "Open-Meteo day boundary")
    _require(doc["daily_units"]["precipitation_sum"] == "mm"
             and doc["daily_units"]["time"] == "iso8601", "Open-Meteo units")
    # ERA5 returns a grid centre. Allow at most 0.30 degree along either axis.
    _location(doc["latitude"], doc["longitude"], site, 300000)
    values = doc["daily"]["precipitation_sum"]
    _require(doc["daily"]["time"] == dates and isinstance(values, list) and len(values) == 7,
             "Open-Meteo week mismatch")
    return [_cmm(value) for value in values]


def _power(doc, site, dates):
    keys = [day.replace("-", "") for day in dates]
    header = doc["header"]
    _require(header["time_standard"] == "UTC" and header["start"] == keys[0]
             and header["end"] == keys[-1], "POWER day boundary")
    _require(doc["parameters"]["PRECTOTCORR"]["units"] == "mm/day", "POWER units")
    _require(doc["geometry"]["type"] == "Point" and "MERRA2" in header["sources"]
             and isinstance(header["sources"], list), "POWER source")
    point = doc["geometry"]["coordinates"]
    _require(isinstance(point, list) and len(point) >= 2, "POWER coordinates")
    _location(point[1], point[0], site, 0)
    values = doc["properties"]["parameter"]["PRECTOTCORR"]
    _require(isinstance(values, dict) and sorted(values) == keys, "POWER week mismatch")
    fill = _fixed(header["fill_value"], 2)
    result = [_cmm(values[key]) for key in keys]
    _require(fill not in result, "POWER missing data marker")
    return result


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def collect(site, start, get):
    """get(url) -> (integer HTTP status, bytes). Validate each source in order."""
    sources = urls(site, start)
    dates = week(start)
    readings = []
    for url, adapter in zip(sources, (_open_meteo, _power)):
        status, raw = get(url)
        _require(status == 200, "upstream HTTP error")
        try:
            readings.append(adapter(_decode(raw), site, dates))
        except (TypeError, KeyError, IndexError) as exc:
            raise DataError("unexpected provider schema") from exc
    # Deliberately omit volatile timings, headers and untrusted free text.
    return _canonical([site, start, readings[0], readings[1]])


def summarize(site, start, canonical, threshold_cmm=500):
    """Deterministic policy applied only after node agreement on both series."""
    _require(type(threshold_cmm) is int and 0 < threshold_cmm <= MAX_CMM, "threshold")
    _require(isinstance(canonical, str) and len(canonical) <= 512, "invalid observation")
    try:
        data = json.loads(canonical)
    except (ValueError, RecursionError) as exc:
        raise DataError("invalid observation") from exc
    _require(isinstance(data, list) and len(data) == 4 and site in SITES
             and data[:2] == [site, start] and _canonical(data) == canonical, "wrong observation")
    for series in data[2:]:
        _require(isinstance(series, list) and len(series) == 7 and all(
            type(n) is int and 0 <= n <= MAX_CMM for n in series), "invalid series")
    days = []
    for date, a, b in zip(week(start), data[2], data[3]):
        if min(a, b) >= threshold_cmm:
            decision = "both_at_or_above"
        elif max(a, b) < threshold_cmm:
            decision = "both_below"
        else:
            decision = "disagree"
        days.append({"date": date, "open_meteo_cmm": a, "nasa_power_cmm": b, "decision": decision})
    return {"site": site, "start": start, "threshold_cmm": threshold_cmm, "days": days}
