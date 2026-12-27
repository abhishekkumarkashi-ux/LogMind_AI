import runpy
import socket
import sys
from pathlib import Path

import pytest

runner = runpy.run_path(str(Path(__file__).resolve().parents[2] / "kaggle_endurance_runner.py"))


def test_port_probe_rejects_listener_then_accepts_closed_port():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        with pytest.raises(SystemExit, match="Cannot use"):
            runner["check_port"](port)
    runner["check_port"](port)


def verdict(**changes):
    result = {
        "rss_samples": [(0, 90), (60, 92)],
        "api_exit_code": 0,
        "total_http_requests": 10,
        "total_http_failed": 0,
        "total_events_expected": 100,
        "total_events_accepted": 100,
        "failures": [],
        "ml_probe": {"pre_check_passed": True, "post_check_passed": True},
        "post_shutdown_sqlite": {
            "quick_check": "ok",
            "foreign_keys_ok": True,
            "pending_logs": 0,
            "count_matches_accepted": True,
        },
        "reconciliation": {
            "pending_after_drain": 0,
            "replay_http_status": 200,
            "analytics_status": 200,
            "report_status": 200,
            "replay_expected": 10,
            "replay_duplicates": 10,
            "replay_inserted": 0,
            "analytics_total": 100,
            "report_total": 100,
            "analytics_errors": 5,
            "report_errors": 5,
        },
    }
    for key, value in changes.items():
        if key in result:
            result[key] = value
        elif value is None:
            del result["reconciliation"][key]
        else:
            result["reconciliation"][key] = value
    runner["evaluate_pass_fail"](
        result,
        dict(
            ml_probe_enabled=True,
            duration_seconds=60,
            max_http_error_rate=0.001,
            max_absolute_rss_mib=1024,
            max_rss_growth_mib=256,
        ),
    )
    return result["passed"]


def test_complete_endurance_evidence():
    assert verdict()


@pytest.mark.parametrize(
    "change",
    [
        {"reconciliation": {}},
        {"replay_http_status": 500},
        {"analytics_status": 503},
        {"report_status": 403},
        {"replay_inserted": None},
        {"replay_duplicates": 9},
        {"replay_expected": None},
        {"analytics_total": None},
        {"report_total": None},
        {"report_errors": 4},
        {"pending_after_drain": 1},
        {"post_shutdown_sqlite": {}},
        {"ml_probe": {"pre_check_passed": True}},
        {"rss_samples": []},
        {"api_exit_code": 1},
    ],
)
def test_incomplete_or_failed_evidence(change):
    assert not verdict(**change)


def test_memory_floor():
    runner["check_memory"](768 * 1024**2)
    with pytest.raises(SystemExit, match="Insufficient free memory"):
        runner["check_memory"](768 * 1024**2 - 1)


def test_release_cli_rejects_smoke_before_setup(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["runner", "--duration", "60", "--require-release"])
    with pytest.raises(SystemExit) as error:
        runner["parse_args"]()
    assert error.value.code == 2


@pytest.fixture
def sustained():
    config = dict(duration_seconds=3600, target_eps=100, ml_probe_enabled=True)
    summary = dict(
        passed=True,
        elapsed_load_s=3600.05,
        total_events_accepted=360000,
        total_http_failed=0,
        successful_requests=dict(ingest=3600, read=1400, search=59, overview=11, report=11),
        ml_probe=dict(pre_check_passed=True, post_check_passed=True),
        rss_samples=[(t, 95) for t in range(0, 3601, 30)],
    )
    return summary, config


def test_sustained_workload(sustained):
    assert runner["release_gaps"](*sustained) == []


@pytest.mark.parametrize(
    "change",
    [
        {"passed": False},
        {"elapsed_load_s": 3599},
        {"elapsed_load_s": 3800},
        {"total_events_accepted": 359999},
        {"total_http_failed": 1},
        {"ml_probe": {"pre_check_passed": True}},
        {"successful_requests": {"ingest": 3600}},
        {"rss_samples": [(t, 95) for t in range(0, 3601, 120)]},
    ],
)
def test_insufficient_release_evidence(sustained, change):
    summary, cfg = sustained
    assert runner["release_gaps"](summary | change, cfg)


def test_disabled_ml_is_diagnostic_only(sustained):
    summary, cfg = sustained
    assert runner["release_gaps"](summary, cfg | {"ml_probe_enabled": False})


def test_release_mode_changes_exit_decision(sustained):
    summary, cfg = sustained
    summary["total_http_failed"] = 1
    runner["finalize_verdict"](summary, cfg | {"require_release": False})
    assert summary["accepted"] and summary["release_verdict"] == "INCOMPLETE"
    runner["finalize_verdict"](summary, cfg | {"require_release": True})
    assert not summary["accepted"]
    summary["total_http_failed"] = 0
    runner["finalize_verdict"](summary, cfg | {"require_release": True})
    assert summary["accepted"] and summary["release_verdict"] == "PASS"
