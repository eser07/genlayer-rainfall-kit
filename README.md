# GenLayer Rainfall Kit

A two-source precipitation adapter and a single-file GenLayer Intelligent Contract. Try the [seven-day sample](evidence/report.json), [contract](RainWeek.py) or [Türkçe guide](README.tr.md).

**When a validator checks the same evidence, what should agree?** All 14 daily totals must match the leader's readings. The two weather models can still land on opposite sides of a threshold. This kit keeps those two decisions separate.

On 4 January 2024 in Istanbul, one archive put daily precipitation above 5 mm and the other below. The roles reversed three days later. Taking the first available provider would have produced a different decision on both days.

| UTC day | Open-Meteo ERA5 (mm) | NASA POWER MERRA-2 (mm) | At least 5 mm? |
| --- | ---: | ---: | --- |
| 2024-01-01 | 0.70 | 0.03 | Both below |
| 2024-01-02 | 7.60 | 6.77 | Both meet |
| 2024-01-03 | 1.10 | 1.03 | Both below |
| 2024-01-04 | 6.90 | 1.45 | **Disagree** |
| 2024-01-05 | 0.60 | 0.38 | Both below |
| 2024-01-06 | 0.00 | 0.06 | Both below |
| 2024-01-07 | 3.20 | 13.25 | **Disagree** |

## Try the frozen week

Python 3.12 was used for the tests. No account, keys, external packages or network needed for this section. Run from the repository root.

```sh
python3 replay.py
python3 replay.py --threshold-cmm 700 --json
python3 build.py --check
python3 -m unittest -q
```

Open [evidence/report.html](evidence/report.html) locally to see the bilingual chart. The replay checks both archived bodies against [their SHA-256 digests and query URLs](evidence/sources.json). The hashes detect changes against this copy. They cannot authenticate the provider. Rebuild the chart from the saved report with `python3 make_report.py`.

## Use the library

```python
from rainkit import collect, summarize
from replay import offline_get

pair = collect("istanbul", "2024-01-01", offline_get)
result = summarize("istanbul", "2024-01-01", pair, threshold_cmm=500)
for day in result["days"]:
    if day["decision"] == "disagree":
        print(day["date"], day["open_meteo_cmm"], day["nasa_power_cmm"])
```

Each transport implements `get(url) -> (status, body_bytes)`. [rainkit.py](rainkit.py) only constructs the two archive requests. The contract accepts a site key from `istanbul`, `ankara`, `berlin`, `sao_paulo` and an ISO start date. All seven UTC dates must fall within 2001–2024. Review the coordinates in `SITES` before extending it. Keeping a bounded archive avoids partial current days.

Optional live calls use the public endpoints, perform no writes and leave the fixtures intact. The CLI refuses redirects and sets a 25-second timeout per request. An archive can revise data. Compare the canonical readings, not HTTP timing fields.

```sh
python3 replay.py --live --site ankara --start 2024-02-26
python3 replay.py --live --site sao_paulo --start 2023-12-29
```

## Integrate with GenLayer

[RainWeek.py](RainWeek.py) includes the library inline and pins the Python 0.4 runner listed by [GenVM](https://sdk.genlayer.com/main/). To change the adapters edit `rainkit.py`, to change the contract edit the wrapper in `build.py`, then run `python3 build.py`. Use a compatible execution environment. The [ABI](evidence/abi.json) has two string constructor arguments.

1. Instantiate with `"istanbul"` and `"2024-01-01"`. The initial `report()` returns an empty string.
2. Call `observe()` once. The leader and validators use `gl.nondet.web.get` inside `gl.vm.run_nondet`. The verifier independently fetches both archives and compares the complete normalized string. Each side performs up to two GETs per execution. No LLM or user-provided URLs are involved.
3. Read `report()`. It returns JSON with seven dated rows, two totals per day and one of `both_at_or_above`, `both_below` or `disagree`. A second successful write is prohibited. No payment or other downstream action is triggered.

The wire value is compact JSON `[site,start,open_meteo_cmm[7],nasa_power_cmm[7]]`, with each series in ascending UTC date order. An integer unit is **0.01 mm**. Exact decimal parsing avoids binary floating point. The policy includes equality at the threshold. Five millimetres is a demonstration choice.

The adapters check HTTP 200, UTF-8 JSON, unique keys, units, day boundaries, location and all seven days. They reject nulls, quoted values, invalid precision, fill markers and out-of-range readings. Each body is limited to 32 KiB at parsing. ERA5 can return a grid centre up to 0.30° away along each axis under this policy. POWER must echo the requested point. Provider response timings and irrelevant text never enter the observation. Invalid evidence produces an empty sentinel and the contract raises an error before storage. Transport exceptions can also abort an attempt. A user may retry an unsuccessful observation.

## Reproduce the GenLayer tests

See [verification and limitations](VERIFICATION.md) for the exact tool versions, SDK bundle and expected output. The Direct suite uses the real SDK with mocked web replies. The live archive checks were run separately outside the VM. No public deployment or on-chain finality is claimed.

## Data credits and limits

- [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api), ECMWF Copernicus ERA5, daily `precipitation_sum`, GMT. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [free endpoint](https://open-meteo.com/en/terms) is for non-commercial use and subject to request limits. Check the terms for your deployment, including validator fan-out and retries.
- [NASA POWER daily API](https://power.larc.nasa.gov/docs/services/api/temporal/daily/), v2.10.5, MERRA-2 `PRECTOTCORR`, UTC. Data courtesy of the NASA Langley Research Center POWER Project, funded by the NASA Earth Science Division. [Acknowledgment guide](https://power.larc.nasa.gov/docs/referencing/).
- Archived 13 December 2026. Raw responses are retained. The chart and table convert daily totals into common units and classify them. The reanalysis grids and estimation methods differ. These are model estimates, including frozen precipitation as water equivalent. Neither source is a local rain gauge. Agreement does not establish ground truth or independence. No source endorses this project.

Developed with AI assistance for a reproducible, educational GenLayer integration.
