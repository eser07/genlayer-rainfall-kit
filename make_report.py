"""Render the saved seven-day comparison. No dependencies or network requests."""

import json
import sys
from datetime import date, timedelta
from html import escape
from pathlib import Path

from rainkit import MAX_CMM


EVIDENCE = Path(__file__).resolve().parent / "evidence"
OUTCOMES = {
    "both_at_or_above": ("Both meet the threshold", "İkisi de eşiğe ulaştı"),
    "both_below": ("Both below", "İkisi de eşiğin altında"),
    "disagree": ("Split decision", "Sonuçlar farklı"),
}


def amount(value, name):
    if type(value) is not int or not 0 <= value <= MAX_CMM:
        raise ValueError(f"{name} must be an integer between 0 and {MAX_CMM}")
    return value


def validate(data):
    if not isinstance(data, dict) or not isinstance(data.get("site"), str) or not data["site"].strip():
        raise ValueError("Expected an object with a site name")
    first = date.fromisoformat(data["start"])
    if first.isoformat() != data["start"]:
        raise ValueError("Expected start in YYYY-MM-DD format")
    limit = amount(data["threshold_cmm"], "threshold_cmm")
    if limit == 0:
        raise ValueError("Threshold must be positive")
    days = data["days"]
    if not isinstance(days, list) or len(days) != 7:
        raise ValueError("Expected seven daily observations")
    for i, day in enumerate(days):
        expected = (first + timedelta(days=i)).isoformat()
        if not isinstance(day, dict) or day.get("date") != expected:
            raise ValueError(f"Expected day {i + 1} to be {expected}")
        a = amount(day["open_meteo_cmm"], expected + " open_meteo_cmm")
        b = amount(day["nasa_power_cmm"], expected + " nasa_power_cmm")
        result = "disagree"
        if min(a, b) >= limit:
            result = "both_at_or_above"
        elif max(a, b) < limit:
            result = "both_below"
        if day.get("decision") != result:
            raise ValueError(f"Decision inconsistent with the amounts on {expected}")


def decimal(n):
    return f"{n // 100}.{n % 100:02d}"


def percent(value, scale):
    return decimal((value * 10000 + scale // 2) // scale) + "%"


STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#edf3f5;color:#162e44;font:16px/1.45 system-ui,sans-serif}
main{margin:3vw auto;width:min(96%,940px);background:white;border:1px solid #cfdee4;border-radius:16px;overflow:hidden}
header,section,footer{padding:22px 4%}
header{color:white;background:#12314c}
h1,h2,p{margin:0}
h1{font-size:clamp(1.55rem,4vw,2.25rem);letter-spacing:-.03em;line-height:1.2;margin:8px 0 14px}
h2{font-size:1.15rem}
[lang=tr]{display:block;font-size:.88em;font-weight:400;color:#486071}
header [lang=tr]{color:#cbe3ed}
.meta{font-size:.9rem;color:#8de3d7;font-weight:600}
.summary{display:flex;gap:18px;align-items:center;background:#f2f7fa;padding:16px 4%}
.summary strong{font-size:1.8rem;letter-spacing:-.04em}
.summary p{font-variant-numeric:tabular-nums}
table{border-collapse:collapse;width:100%;text-align:left;font-size:.91rem;font-variant-numeric:tabular-nums}
th,td{padding:11px 6px;border-bottom:1px solid #dce6eb}
th[scope=row]{white-space:nowrap;font-weight:550}
th:nth-child(2){width:58%}
.split{background:#fff6df;color:#7a4000}
.split th{border-left:3px solid #b36200}
.split [lang=tr]{color:inherit}
.series{display:grid;align-items:center;gap:8px;grid-template-columns:68px 1fr 63px;font-size:.85rem;color:#163248}
.series+.series{margin-top:4px}
.track{background:#e4ebf0;position:relative;height:10px;border-radius:2px}
.track:after{content:"";position:absolute;left:var(--limit);top:-3px;height:16px;border-left:2px dashed #14293e}
.track i{display:block;height:100%;background:#007e75}
.series+.series i{background:#5352b3}
.series b{text-align:right}
.key{font-size:.88rem;margin:8px 0 0}
footer{background:#f6f9fa;font-size:.9rem}
footer p{margin-top:9px}
a{color:#185589;text-underline-offset:2px}
@media(max-width:680px){
 main{width:100%;margin:0;border:0;border-radius:0}
 .summary{gap:10px}
 thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
 tbody,tr{display:grid}
 tr{grid-template-columns:auto 1fr;padding:10px 3px;border-bottom:1px solid #dce6eb}
 th,td{padding:3px;border:0}
 td:nth-child(2){grid-column:1/-1;grid-row:2}
 td:last-child{grid-column:2;grid-row:1;text-align:right}
 .split th{padding-left:6px}
}
@media print{
 body{background:white;font-size:10pt;print-color-adjust:exact}
 main{width:100%;margin:0;border:0}
 header,section,footer,.summary{padding:10px 2%}
 header,header [lang=tr],.meta{color:#162e44;background:white}
 th,td{padding:6px 3px}tr,footer{break-inside:avoid}
 .track i{border-top:9px solid #007e75}
 .series+.series i{border-color:#5352b3}
}
"""


def render(data):
    validate(data)
    site = data["site"].strip()
    site = "İstanbul" if site.lower() == "istanbul" else escape(site)
    days, limit = data["days"], data["threshold_cmm"]
    peak = max(max(d["open_meteo_cmm"], d["nasa_power_cmm"], limit) for d in days)
    scale = (peak // 100 + 1) * 100
    different = [d["date"] for d in days if d["decision"] == "disagree"]
    threshold = decimal(limit)

    def series(label, value):
        return f"""<div class="series"><span>{label}</span>
<span class="track" aria-hidden="true"><i style="width:{percent(value, scale)}"></i></span>
<b>{decimal(value)}</b></div>"""

    def row(d):
        en, tr = OUTCOMES[d["decision"]]
        mark = ' class="split"' if d["decision"] == "disagree" else ""
        return f"""<tr{mark}><th scope="row">{d['date']}</th>
<td>{series('ERA5', d['open_meteo_cmm'])}{series('MERRA-2', d['nasa_power_cmm'])}</td>
<td><b>{en}</b><span lang="tr">{tr}</span></td></tr>"""

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{site} · Precipitation threshold / Yağış eşiği · {days[0]['date']}</title>
<style>{STYLE}</style></head><body><main>
<header><p class="meta">{site} &nbsp; / &nbsp; {days[0]['date']} – {days[-1]['date']} · UTC</p>
<h1>Did precipitation reach {threshold} mm?
<span lang="tr">Günlük yağış {threshold.replace('.', ',')} mm’ye ulaştı mı?</span></h1>
<p>Each source is tested separately. An exact match counts. This comparison triggers no payout.
<span lang="tr">Her kaynak ayrı değerlendirilir. Eşiğe eşit değerler de sayılır. Bu karşılaştırma ödeme başlatmaz.</span></p></header>
<div class="summary"><strong>{len(different)}/7</strong>
<p><b>Days with different decisions</b><span lang="tr">Sonuçların ayrıştığı günler</span>
{', '.join(different) or 'None / Yok'}</p></div>
<section><table style="--limit:{percent(limit, scale)}">
<thead><tr><th scope="col">Date<span lang="tr">Tarih</span></th>
<th scope="col">Daily totals (mm)<span lang="tr">Günlük toplamlar (mm)</span></th>
<th scope="col">Decision<span lang="tr">Sonuç</span></th></tr></thead>
<tbody>{''.join(row(d) for d in days)}</tbody></table>
<p class="key">Scale 0–{scale // 100} mm. The dashed line marks the threshold. Highlighted days fall on opposite sides of it.
<span lang="tr">Ölçek 0–{scale // 100} mm. Kesikli çizgi eşiği gösterir. Vurgulanan günlerde yalnızca bir kaynak eşiğe ulaştı.</span></p></section>
<footer><h2>Why can the results differ?<span lang="tr">Sonuçlar neden farklı olabilir?</span></h2>
<p>Both estimates include the water equivalent of frozen precipitation. ERA5 and MERRA-2 combine observations with models on different grids. Local showers can affect grid averages differently. Neither series is a rain gauge at the site.
<span lang="tr">Her iki tahmin de katı yağışın su eşdeğerini içerir. ERA5 ve MERRA-2, gözlemleri farklı ızgaralar üzerinde modellerle birleştirir. Yerel sağanaklar hücre ortalamalarını farklı etkileyebilir. İki seri de noktadaki yağış ölçerden alınmış veri sunmaz.</span></p>
<p><b>Data &amp; attribution / Veri ve atıf</b><br>
<a href="https://open-meteo.com/en/docs/historical-weather-api">Open-Meteo</a> · ECMWF Copernicus ERA5 · precipitation_sum · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a><br>
<a href="https://power.larc.nasa.gov/">NASA POWER</a> · NASA Langley Research Center · MERRA-2 · PRECTOTCORR</p>
<p>Values converted to hundredths of a millimetre for comparison.
<span lang="tr">Karşılaştırma için değerler milimetrenin yüzde biri cinsine dönüştürüldü.</span></p>
</footer></main></body></html>
"""


def main():
    try:
        data = json.loads((EVIDENCE / "report.json").read_text(encoding="utf-8"))
        html = render(data)
        (EVIDENCE / "report.html").write_bytes(html.encode("utf-8"))
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as error:
        print(f"Cannot build report: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
