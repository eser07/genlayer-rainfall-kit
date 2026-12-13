"""Run via pytest with the gltest.direct.pytest_plugin (see README)."""
import json
import re
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
E = ROOT / "evidence"
META = json.loads((E / "sources.json").read_text(encoding="utf-8"))["files"]


def archive(vm, *, power_status=200, change=None):
    for name, spec in META.items():
        raw = (E / name).read_bytes()
        if change and name == "power.json":
            changed = raw.replace(*change)
            assert raw != changed
            raw = changed
        vm.mock_web("^" + re.escape(spec["url"]) + "$", {
            "method": "GET", "status": power_status if name == "power.json" else 200,
            "body": raw,
        })


def deploy(direct_deploy):
    return direct_deploy(str(ROOT / "RainWeek.py"), "istanbul", "2024-01-01")


def test_agreement(direct_vm, direct_deploy):
    c = deploy(direct_deploy)
    direct_vm.check_pickling = True
    assert c.report() == ""
    archive(direct_vm)
    c.observe()
    assert direct_vm.run_validator() is True
    expected = json.loads((E / "report.json").read_text(encoding="utf-8"))
    assert json.loads(c.report()) == expected


def test_provider_revision_is_rejected(direct_vm, direct_deploy):
    c = deploy(direct_deploy)
    archive(direct_vm)
    c.observe()
    direct_vm.clear_mocks()
    # 6.78 would still clear the threshold. The raw reading must agree too.
    archive(direct_vm, change=(b'"20240102":6.77', b'"20240102":6.78'))
    assert direct_vm.run_validator() is False


def test_response_timing_is_ignored(direct_vm, direct_deploy):
    c = deploy(direct_deploy)
    archive(direct_vm)
    c.observe()
    direct_vm.clear_mocks()
    archive(direct_vm, change=(b'"times":{', b'"times":{"elapsed":12,'))
    assert direct_vm.run_validator() is True


def test_http_error_does_not_write(direct_vm, direct_deploy):
    c = deploy(direct_deploy)
    archive(direct_vm, power_status=503)
    with pytest.raises(Exception, match="Incomplete or invalid archive response"):
        c.observe()
    assert c.report() == ""


def test_no_overwrite(direct_vm, direct_deploy):
    c = deploy(direct_deploy)
    archive(direct_vm)
    c.observe()
    first = c.report()
    with pytest.raises(Exception, match="Week already recorded"):
        c.observe()
    assert first and c.report() == first


def test_malformed_leader(direct_vm, direct_deploy):
    c = deploy(direct_deploy)
    archive(direct_vm)
    c.observe()
    assert direct_vm.run_validator(leader_error="no data") is False
    assert direct_vm.run_validator(leader_result=42) is False
    assert direct_vm.run_validator(leader_result='[]') is False


def test_invalid_constructor(direct_deploy):
    with pytest.raises(Exception, match="Invalid site or date"):
        direct_deploy(str(ROOT / "RainWeek.py"), "istanbul", "2023-02-29")


def test_abi(direct_vm):
    from gltest.direct.loader import load_contract_class
    contract = load_contract_class(ROOT / "RainWeek.py", direct_vm)
    from genlayer._internal.get_schema import get_schema
    schema = get_schema(contract)
    assert json.loads(json.dumps(schema)) == json.loads((E / "abi.json").read_bytes())
