"""A hard stop can leave state files full of NUL bytes; loaders must recover, not crash."""

from provenant.cost_tracker import CostTracker
from provenant.lanes import LaneUsage


def test_cost_ledger_recovers_from_torn_file(tmp_path):
    ledger = tmp_path / "cost_ledger.json"
    ledger.write_bytes(b"\x00" * 480)
    t = CostTracker(budget_usd=8.0, ledger_path=ledger)
    assert t.spent_usd == 0.0
    assert (tmp_path / "cost_ledger.corrupt").exists()


def test_lane_usage_recovers_and_writes_atomically(tmp_path):
    path = tmp_path / "lane_usage.json"
    path.write_bytes(b"\x00" * 572)
    u = LaneUsage(path)
    u.record("groq1", 100)
    assert (tmp_path / "lane_usage.corrupt").exists()
    assert LaneUsage(path)._day("groq1")["tokens"] == 100
    assert not (tmp_path / "lane_usage.tmp").exists()
