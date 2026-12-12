"""exposure.py: parsing, delta-dollar math and reconciliation with fake accounts/tickers.

No network: market data comes from a stub. No personal data: tickers XYZ/ABC/QQQZ
and round numbers only.
"""
from datetime import date

import pytest

from conftest import load_script

AS_OF = date(2030, 1, 2)
LEV = {"XYZL": ("XYZ", 2.0)}


@pytest.fixture(scope="module")
def ex():
    return load_script("exposure.py")


ACCOUNT_A = """---
account_name: TAXABLE
total_value: 20000
cash: 2000
---

## Positions (Jan 2, 2030 screenshot)

Notes line that is not a table.

| Ticker | Shares | Cost/sh | Price | Value | % acct | P&L |
|---|---|---|---|---|---|---|
| XYZ | 100 | $80.00 | $100.00 | $10,000 | 50% | +$2,000 |
| XYZL (W) | 200 | $30.00 | $25.00 | $5,000 | 25% | −$1,000 |

| Option | Qty | Credit | Mark | Value | P&L |
|---|---|---|---|---|---|
| XYZ $120C Mar 15 2030 (short) | −1 | $3.00 | $1.00 | −$100 | +$200 |
| XYZ $90P Feb 15 2030 (short) | −1 | $2.00 | $1.00 | −$100 | +$100 |

## Flags
| XYZ | 999 | $1 | $1 | $999 | | |
"""

ACCOUNT_B = """---
account_name: LOTTO
total_value: 3200
cash: 3000
---

## Positions (Jan 2, 2030 screenshot)

| Option | Qty | Cost/sh | Mark | Value | P&L |
|---|---|---|---|---|---|
| ABC $50C Jun 20 '30 | 2 | $2.00 | $1.00 | $200 | −50% |
| QQQZ weird label | 1 | $1.00 | $1.00 | $100 | 0% |
"""


class StubMarket:
    def __init__(self, iv=None, rv=None, px=None):
        self.iv, self.rv, self.px = iv or {}, rv or {}, px or {}

    def price(self, t):
        return self.px.get(t)

    def option_iv(self, t, expiry, strike, kind):
        return self.iv.get((t, strike))

    def realized_vol(self, t):
        return self.rv.get(t)

    def returns(self, t):
        return None


def write_accounts(tmp_path):
    (tmp_path / "a.md").write_text(ACCOUNT_A)
    (tmp_path / "b.md").write_text(ACCOUNT_B)
    return tmp_path


# ---------------------------------------------------------------- parsing

def test_option_label_parsing(ex):
    o = ex.parse_option_label("XYZ $120C Mar 15 2030 (short)", AS_OF)
    assert o == {"underlying": "XYZ", "strike": 120.0, "kind": "call",
                 "expiry": date(2030, 3, 15), "side": "short"}
    assert ex.parse_option_label("ABC $50C Jun 20 '30", AS_OF)["expiry"] == date(2030, 6, 20)
    # no year: next occurrence on/after as_of
    assert ex.parse_option_label("ABC $50P Jan 1", AS_OF)["expiry"] == date(2031, 1, 1)
    assert ex.parse_option_label("not an option", AS_OF) is None


def test_parse_account_reads_only_positions_section(ex):
    fm, rows = ex.parse_account(ACCOUNT_A, AS_OF)
    assert fm == {"account": "TAXABLE", "total_value": 20000.0, "cash": 2000.0}
    labels = [r.label for r in rows]
    assert labels == ["XYZ", "XYZL (W)", "XYZ $120C Mar 15 2030 (short)", "XYZ $90P Feb 15 2030 (short)"]
    xyzl = rows[1]
    assert xyzl.ticker == "XYZL" and xyzl.qty == 200 and xyzl.value == 5000
    assert rows[2].qty == -1 and rows[2].value == -100     # short sign kept


def test_unparseable_rows_are_skipped_not_guessed(ex):
    _, rows = ex.parse_account(ACCOUNT_B, AS_OF)
    assert [r.label for r in rows] == ["ABC $50C Jun 20 '30"]


# ---------------------------------------------------------------- math

def test_bs_delta_bounds_and_expiry(ex):
    assert 0.5 < ex.bs_delta(100, 100, 0.5, 0.3, "call") < 0.6
    assert -0.5 < ex.bs_delta(100, 100, 0.5, 0.3, "put") < -0.4
    assert ex.bs_delta(110, 100, 0, 0.3, "call") == 1.0
    assert ex.bs_delta(110, 100, 0, 0.3, "put") == 0.0
    assert ex.bs_delta(90, 100, 0, 0.3, "put") == -1.0


def test_equity_and_leveraged_exposure(ex):
    stock = ex.Row("A", "equity", "XYZ", "XYZ", 100, 100.0, 10_000)
    lev = ex.Row("A", "equity", "XYZL", "XYZL", 200, 25.0, 5_000)
    e1 = ex.row_exposure(stock, None, None, "", AS_OF, LEV)
    e2 = ex.row_exposure(lev, None, None, "", AS_OF, LEV)
    assert (e1.bucket, e1.underlying, e1.delta_dollars) == ("stocks", "XYZ", 10_000)
    # leveraged ETF: 2x and rolled up to its underlying
    assert (e2.bucket, e2.underlying, e2.delta_dollars) == ("leveraged", "XYZ", 10_000)


def test_option_signs_and_side_metrics(ex):
    o_call = ex.parse_option_label("XYZ $120C Mar 15 2030 (short)", AS_OF)
    o_put = ex.parse_option_label("XYZ $90P Feb 15 2030 (short)", AS_OF)
    o_long = ex.parse_option_label("XYZ $110C Jun 20 2030", AS_OF)
    sc = ex.row_exposure(ex.Row("A", "option", "sc", "XYZ", -1, 1.0, -100, o_call), 100, 0.4, "chain", AS_OF, LEV)
    sp = ex.row_exposure(ex.Row("A", "option", "sp", "XYZ", -1, 1.0, -100, o_put), 100, 0.4, "chain", AS_OF, LEV)
    lc = ex.row_exposure(ex.Row("A", "option", "lc", "XYZ", 2, 5.0, 1_000, o_long), 100, 0.4, "chain", AS_OF, LEV)
    assert sc.delta_dollars < 0 and sc.upside_capped == 12_000 and sc.bucket == "short_opt"
    assert sp.delta_dollars > 0 and sp.max_assignment == 9_000      # short put ADDS exposure
    assert lc.delta_dollars > 0 and lc.premium_at_risk == 1_000 and lc.bucket == "long_opt"
    # delta$ = delta x 100 x contracts x spot
    assert lc.delta_dollars == pytest.approx(lc.delta * 100 * 2 * 100, rel=1e-2)


def test_option_on_leveraged_etf_counts_leverage(ex):
    o = ex.parse_option_label("XYZL $25C Jun 20 2030", AS_OF)
    e = ex.row_exposure(ex.Row("A", "option", "x", "XYZL", 1, 2.0, 200, o), 25, 0.8, "chain", AS_OF, LEV)
    assert e.underlying == "XYZ"
    assert e.delta_dollars == pytest.approx(e.delta * 100 * 25 * 2, rel=1e-2)


def test_delta_source_fallbacks(ex):
    o = ex.parse_option_label("XYZ $100C Jun 20 2030", AS_OF)
    r = ex.Row("A", "option", "x", "XYZ", 1, 5.0, 500, o)
    assert ex.row_exposure(r, 100, None, "rv", AS_OF, LEV).delta_source == "default"
    assert ex.row_exposure(r, 100, 0.3, "rv", AS_OF, LEV).delta_source == "rv"
    expired = ex.parse_option_label("XYZ $100C Jan 1 2030", AS_OF)
    e = ex.row_exposure(ex.Row("A", "option", "x", "XYZ", 1, 0.0, 0, expired), 110, 0.3, "chain", AS_OF, LEV)
    assert (e.delta, e.delta_source) == (1.0, "expired")


def test_realized_multiple(ex):
    und = [0.01, -0.02, 0.015, -0.005, 0.02, -0.01, 0.005, 0.0, -0.015, 0.01, 0.012]
    etf = [2 * x for x in und]
    assert ex.realized_multiple(etf, und) == pytest.approx(2.0)
    assert ex.realized_multiple(etf[:5], und[:5]) is None        # too little data


# ---------------------------------------------------------------- end to end

def test_compute_reconciles_and_rolls_up(ex, tmp_path):
    mkt = StubMarket(iv={("XYZ", 120.0): 0.4, ("XYZ", 90.0): 0.4, ("ABC", 50.0): 0.6},
                     rv={"XYZ": 0.40, "ABC": 0.60, "SPY": 0.20}, px={"ABC": 45.0})
    s = ex.compute(write_accounts(tmp_path), market=mkt, as_of=AS_OF, leveraged=LEV)
    assert s["nav"] == 23_200
    cap = s["capital"]
    assert cap["stocks"] == 10_000 and cap["leveraged"] == 5_000
    assert cap["long_opt"] == 200 and cap["short_opt"] == -200 and cap["cash"] == 5_000
    # the unparseable $100 row lands in 'other' so the buckets still sum to NAV
    assert cap["other"] == pytest.approx(3_200)
    assert sum(cap.values()) == pytest.approx(s["nav"])
    top = s["by_underlying"][0]
    assert top["underlying"] == "XYZ"
    assert top["stocks"] == 10_000 and top["leveraged"] == 10_000      # XYZL rolled up at 2x
    assert top["max_assignment"] == 9_000 and top["upside_capped"] == 12_000
    assert s["gross_x"] >= s["net_x"] > 0
    assert s["flagged_deltas"] == []
    # vol-weighted: XYZ at 2x SPY's volatility counts double
    xyz_rows = [r for r in s["rows"] if r["underlying"] == "XYZ"]
    assert top["vol_weighted"] == pytest.approx(sum(r["delta_dollars"] for r in xyz_rows) * 2)
    assert set(s["per_account"]) == {"TAXABLE", "LOTTO"}


def test_compute_offline_flags_rough_deltas(ex, tmp_path):
    s = ex.compute(write_accounts(tmp_path), market=StubMarket(), as_of=AS_OF, leveraged=LEV)
    assert len(s["flagged_deltas"]) == 3
    assert s["vol_weighted_x"] is None
