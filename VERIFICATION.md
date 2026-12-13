# Verification record · 13 December 2026

The [sample report](evidence/report.json) comes from two archived HTTP responses. It is also the expected value in the GenLayer Direct agreement test. The SDK checks replay those bytes with mocked HTTP, so readers do not need a wallet or a functioning archive to test the contract after installing the tools.

| Check | Observed result |
| --- | --- |
| Windows Python 3.12.16 and Ubuntu Python 3.12.3 | 21 standard-library tests passed on each |
| Rebuild comparison | Generated RainWeek.py matches build.py and rainkit.py |
| genvm-linter 0.11.0 | All three static checks passed |
| GenLayer Direct, Python 0.4 runner, Ubuntu 24.04 | 8 tests passed |
| ABI | SDK schema matches [abi.json](evidence/abi.json) |
| Live HTTPS from a separate client | Two archives responded for Istanbul, Ankara and São Paulo |

The [Direct tests](checks/direct.py) cover agreement and function serialization, a one-hundredth change in a reading, timing-only changes, an HTTP 503, overwrite protection, a malformed leader, an impossible date and the contract ABI. The negative comparison uses 6.78 mm in place of 6.77 mm. Both are above the threshold. The validator still rejects the changed evidence.

## Standard library

```sh
python3 build.py --check
python3 -m unittest -q
python3 replay.py
```

## Direct mode on Linux with Python 3.12

Create a new virtual environment outside the repository. The initial dependency and runner downloads require internet access. The version pin matters because this SDK uses `genlayer.contract.Contract` and `genlayer.vm.run_nondet`.

```sh
python3.12 -m venv /tmp/rainweek-env
. /tmp/rainweek-env/bin/activate
python -m pip install genlayer-test==0.30.2 genvm-linter==0.11.0 cloudpickle==3.1.2 pytest==9.2.0
genvm-lint lint RainWeek.py
export GENVM_VERSION=v0.6.0-rc19
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
python -m pytest -p gltest.direct.pytest_plugin -p no:cacheprovider -q checks/direct.py
```

For an exact local bundle replay, use the following before the last command. This is the source used in verification. The [official Manager archive](https://github.com/genlayerlabs/genvm-manager/releases/tag/v0.6.0-rc19) is about 326 MB. Its SHA-256 was checked before unpacking. Only Python runner archives are needed.

```sh
(
  set -eu
  cd "$VIRTUAL_ENV"
  curl -fsSL --proto '=https' --proto-redir '=https' \
    https://github.com/genlayerlabs/genvm-manager/releases/download/v0.6.0-rc19/genvm-universal.tar.xz -o manager.tar.xz
  echo '2485b7ea5b67e01d42a554cbd4aed136ab4a5ebaa2bf8a32f3ac850a405c8be2  manager.tar.xz' | sha256sum -c -
  mkdir -p mgr
  python - <<'PY'
import tarfile
with tarfile.open("manager.tar.xz") as src:
    for member in src:
        if any(s in member.name for s in ("/py-genlayer/", "/py-lib-genlayer-std/", "/py-lib-protobuf/")):
            src.extract(member, "mgr", filter="data")
PY
)
export GENVM_PREBUILT_DIR="$VIRTUAL_ENV/mgr"
```

### Results and scope

- A separate HTTP client fetched 1–7 January 2024 in Istanbul, 26 February–3 March 2024 in Ankara and 29 December 2023–4 January 2024 in São Paulo. Only the Istanbul bodies are preserved. The latter two checks exercised leap day, negative coordinates and the year boundary.
- GenVM linter 0.11.0's combined check tried to load the older `genlayer.py.get_schema` path. The recorded checks use the standalone linter and the installed SDK's actual `genlayer._internal.get_schema` via Direct. The schema test is tied to the SDK version.
- Direct 0.30.2 does not fully emulate nested VM sandboxes. The example uses an explicit verifier in `run_nondet` which re-fetches the evidence, checks that the leader returned a string and compares it byte-for-byte as canonical ASCII JSON. The agreement test enables the Direct serialization check.
- Direct runs a contract locally and replays a validator callback. It does not simulate network finality, real transaction rollback across nodes, gas, validator HTTP quotas, provider availability inside GenVM or a public testnet deployment. Live data access and SDK execution are distinct checks.
- See [credits and terms](README.md#data-credits-and-limits). Use the recorded fixtures for routine tests.
