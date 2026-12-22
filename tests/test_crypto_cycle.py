"""crypto-cycle.py formatting with partial API data (rate limits leave fields empty). Synthetic values, no network."""

PARTIAL = {
    "date": "2026-01-05",
    "price": 50000.0,
    "composite_score": 2.0,
    "signal": "Maximum Opportunity",
    "sub_scores": {"MVRV Z-Score": 1.0, "Rainbow": None, "LTH MVRV": 12.0},
    "mvrv": 0.9,
}


def test_dashboard_handles_missing_sub_score(cyc):
    out = cyc.format_dashboard(PARTIAL)
    assert "Rainbow" in out and "n/a" in out
    assert "█" * 10 in out          # a score above 10 is clamped, not overflowing


def test_markdown_without_realized_price(cyc):
    md = cyc.format_markdown(PARTIAL)
    assert "realized price unavailable" in md
    assert "| Rainbow | n/a |" in md


def test_markdown_with_realized_price(cyc):
    md = cyc.format_markdown({**PARTIAL, "realized_price": 40000.0})
    assert "+25.0% vs realized price" in md
