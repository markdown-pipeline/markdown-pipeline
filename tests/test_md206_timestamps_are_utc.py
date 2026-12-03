"""MD-206 AC3 (test part): every timestamp the app writes comes from the UTC clock (``datetime.now(timezone.utc)``), whatever time zone the machine is in.
The wrong time seen in the first minute after boot is the host's clock (a local-time hardware clock until NTP steps it), not the code (comment 11161);
this pins today's behaviour so a later change cannot introduce a real time-zone bug. No behaviour change."""
import time
from datetime import datetime, timezone

import pytest

from mdpipeline import log, vault
from mdpipeline.usage import UsageStore

ZONES = ["Asia/Jerusalem", "America/Los_Angeles", "Pacific/Auckland"]


@pytest.fixture(params=ZONES)
def zone(request, monkeypatch):
    if not hasattr(time, "tzset"):
        pytest.skip("Windows has no time.tzset(): the process time zone can't be switched here; the UTC stamps are covered on Linux")
    monkeypatch.setenv("TZ", request.param)
    time.tzset()
    yield request.param
    monkeypatch.delenv("TZ")
    time.tzset()


def parse(stamp: str) -> float:
    return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S.%fZ" if "." in stamp else "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def test_the_log_timestamp_is_real_utc_in_any_time_zone(zone):
    assert abs(parse(log.now_iso()) - time.time()) < 5


def test_the_vault_timestamp_is_real_utc_in_any_time_zone(zone):
    assert abs(parse(vault._now()) - time.time()) < 5


def test_a_usage_event_time_is_real_utc_in_any_time_zone(zone):
    store = UsageStore()
    store.set_consent("share")
    entry = store._entry({}, "app_opened", {}, True)
    assert abs(parse(entry["at"]) - time.time()) < 5
