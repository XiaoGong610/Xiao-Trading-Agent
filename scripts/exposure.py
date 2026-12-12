#!/usr/bin/env python3
"""Instrument mix and stock-equivalent exposure across all portfolio accounts.

Answers "how aggressive is the portfolio?" by putting stock, leveraged ETFs and
options into one unit. Reads portfolio/accounts/*.md (the Positions tables).

    .venv/bin/python3 scripts/exposure.py            # terminal report
    .venv/bin/python3 scripts/exposure.py --json     # JSON (used by dashboard.py)
    .venv/bin/python3 scripts/exposure.py --offline  # no market data: fallback deltas/vol

==============================================================================
METHODOLOGY
==============================================================================

Two views, because they answer different questions.

1. CAPITAL VIEW: where the dollars sit (exact, no market data)
   Every position row is put into one bucket by its market value:
     stocks      shares of ordinary stocks and 1x ETFs
     leveraged   leveraged ETFs (LEVERAGED registry below, e.g. TSLL = 2x TSLA)
     long_opt    options bought (value = premium you could lose)
     short_opt   options sold (value is negative: what it costs to buy them back)
     cash        frontmatter cash (already net of pending, per account-check)
     other       total_value minus everything above (pending settlements, rows
                 the parser couldn't read). Shown so the buckets reconcile.
   Weakness: dollars are not exposure. $5K of far-OTM calls and $5K of stock
   carry very different risk. That's what view 2 is for.

2. EXPOSURE VIEW: stock-equivalent dollars ("delta dollars")
   Each position is converted into the dollars of the *underlying stock* it
   behaves like for small moves:
     stock / 1x ETF   delta$ = market value
     leveraged ETF    delta$ = market value x leverage, rolled up to the
                      underlying (TSLL -> TSLA at 2x)
     option           delta$ = delta x 100 x contracts x underlying price
                      (x leverage if the option is on a leveraged ETF)
                      Long calls / short puts add exposure; long puts /
                      short calls subtract.
   Headline numbers (all divided by the portfolio's total value, NAV):
     net exposure     sum of delta$. 1.00x = as exposed as a fully invested
                      all-stock portfolio. Cash pulls it down; leverage and
                      short puts push it up.
     gross exposure   sum of |delta$|. Netting hides size: long stock + short
                      calls nets down while both legs still carry risk.
     leveraged + options share   |delta$| from leveraged ETFs and options.
     upside capped    strike x 100 x contracts of covered calls.
   Why delta dollars: it is the only common unit that adds stock, leveraged
   ETFs and options honestly (premium undercounts leverage; notional
   overcounts it). It's the brokers' "beta-weighted delta" idea, and it rolls
   up by underlying, which exposes hidden concentration (e.g. shares of XYZ
   + a 2x XYZ ETF + XYZ calls, held across different accounts).

   How delta is obtained, best source first (each row records its source):
     chain     implied vol for that strike/expiry from the live option chain
               (yfinance), then Black-Scholes delta
     rv        if no quote: 60-day realized volatility of the underlying as the
               volatility input
     default   if no data at all: DEFAULT_VOL (50%), flagged as rough
     expired   past expiry: delta is 1 if in the money, else 0

KNOWN BLIND SPOTS, and the extra columns that cover them
   a. Delta is a snapshot (gamma). Far-OTM long calls show tiny delta but can
      gain fast on a rally; short puts lose faster as the stock falls. So for
      options we also show:
        premium_at_risk   long options: the most you can lose (their value)
        max_assignment    short puts: strike x 100 x contracts, the cash
                          needed if assigned (the real downside, not delta)
   b. Leveraged ETFs are 2x *daily*. Over weeks they decay in choppy markets.
      `realized_multiple` = beta of the ETF's daily returns to its underlying
      over 60 days, shown next to the nominal leverage.
   c. Exposure is not risk: $10K of a 70%-vol stock is not $10K of a 20%-vol
      stock. `vol_weighted` = delta$ x (underlying 60-day vol / SPY 60-day
      vol). 60 days rather than 20 so one earnings gap doesn't swing it.
      A second column only; delta$ stays the headline.
   d. Correlation is ignored (e.g. a stock, its sector peers and crypto names
      that move together).
      That is scripts/correlation.py's job; this script doesn't duplicate it.
   e. Covered calls subtract delta but cap only the upside: the downside of
      the shares is untouched. Read net exposure together with gross and
      "upside capped".
   f. Quotes off-hours or on illiquid long-dated options can be stale; rows
      using 'rv' or 'default' deltas are flagged.

All math functions are pure (no I/O) and tested in tests/test_exposure.py with
fake tickers. Market data comes through the MarketData class so tests can pass
a stub.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ACCOUNTS_DIR = ROOT / "portfolio" / "accounts"

RISK_FREE = 0.04          # same as option-scores.py
DEFAULT_VOL = 0.50        # last-resort volatility input (flagged 'default')
VOL_DAYS = 60             # realized-vol / beta window (see blind spot c)
BENCHMARK = "SPY"

# Leveraged ETFs: ticker -> (underlying, nominal daily leverage).
# Add new ones here; anything not listed is treated as 1x.
LEVERAGED: dict[str, tuple[str, float]] = {
    "TSLL": ("TSLA", 2.0), "TSLT": ("TSLA", 2.0), "TSLQ": ("TSLA", -1.0),
    "NVDL": ("NVDA", 2.0), "NVDU": ("NVDA", 2.0), "AMZU": ("AMZN", 2.0),
    "CONL": ("COIN", 2.0), "MSTU": ("MSTR", 2.0), "MSTX": ("MSTR", 2.0),
    "TQQQ": ("QQQ", 3.0), "SQQQ": ("QQQ", -3.0), "QLD": ("QQQ", 2.0),
    "UPRO": ("SPY", 3.0), "SSO": ("SPY", 2.0), "SPXL": ("SPY", 3.0),
    "SOXL": ("SOXX", 3.0), "SOXS": ("SOXX", -3.0), "USD": ("SMH", 2.0),
    "BITX": ("IBIT", 2.0),
}

MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}

# Option labels as written in the account files:
#   "AMZN $290C Jan 8 2027 (short)" · "CRCL $150C Dec 17 2027" · "TSLL $13C Dec 31 '26"
OPTION_LABEL_RE = re.compile(
    r"^(?P<ticker>[A-Z]{1,5}) \$(?P<strike>\d+(?:\.\d+)?)(?P<kind>[CP])"
    r" (?P<mon>[A-Z][a-z]{2}) (?P<day>\d{1,2})(?:,? '?(?P<year>\d{2,4}))?"
    r"(?: \((?P<side>short|long)\))?(?: ×\d+)?$")
TICKER_CELL_RE = re.compile(r"^([A-Z]{1,5})(?: \([A-Z]\))?$")   # "TSLL (W)" -> TSLL
NUM_RE = re.compile(r"-?[\d,]+(?:\.\d+)?")


# ---------------------------------------------------------------- parsing

def parse_num(text: str):
    """'$1,345.50' -> 1345.5 · '−$795' -> -795.0 · '−1' -> -1.0 · '—' -> None."""
    t = text.replace("−", "-").replace("–", "-").replace("*", "").replace("$", "").strip()
    m = NUM_RE.search(t)
    return float(m.group(0).replace(",", "")) if m else None


def parse_option_label(label: str, as_of: date) -> dict | None:
    """Parse an option label. A missing year means the next such date on or after as_of."""
    m = OPTION_LABEL_RE.match(label.replace("*", "").strip())
    if not m:
        return None
    mon, day = MONTHS.get(m["mon"]), int(m["day"])
    if not mon:
        return None
    if m["year"]:
        year = int(m["year"])
        year = year + 2000 if year < 100 else year
    else:
        year = as_of.year if date(as_of.year, mon, day) >= as_of else as_of.year + 1
    return {"underlying": m["ticker"], "strike": float(m["strike"]),
            "kind": "call" if m["kind"] == "C" else "put",
            "expiry": date(year, mon, day), "side": m["side"]}


@dataclass
class Row:
    account: str
    kind: str                  # 'equity' | 'option'
    label: str
    ticker: str                # equity ticker, or the option's underlying symbol
    qty: float                 # shares, or contracts (negative = short)
    price: float | None        # share price, or option mark
    value: float               # market value as shown (negative for short options)
    option: dict | None = None


def _section(text: str, title: str) -> str:
    m = re.search(rf"^## {title}.*?$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


def parse_account(text: str, as_of: date) -> tuple[dict, list[Row]]:
    """Frontmatter numbers + position rows from one account file's Positions section."""
    fm = {}
    fm_m = re.match(r"^---\n(.*?)\n---", text, re.S)
    if fm_m:
        for line in fm_m.group(1).splitlines():
            if re.match(r"^(account_name|total_value|cash):", line):
                k, v = line.split(":", 1)
                fm[k] = v.strip().strip('"')
    account = fm.get("account_name", "?")
    rows: list[Row] = []
    cols: dict[str, int] = {}
    for line in _section(text, "Positions").splitlines():
        if not line.startswith("|") or re.match(r"^\|[\s:|-]+\|$", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        first = cells[0].replace("*", "").strip()
        low = [c.replace("*", "").strip().lower() for c in cells]
        if low[0] in ("ticker", "option", "position", "symbol"):
            def find(*names):
                return next((i for i, c in enumerate(low) if any(c.startswith(n) for n in names)), None)
            cols = {"qty": find("shares", "qty"), "price": find("price", "mark"),
                    "value": find("value")}
            continue
        if not cols or cols.get("value") is None or len(cells) <= cols["value"]:
            continue
        value = parse_num(cells[cols["value"]])
        qty = parse_num(cells[cols["qty"]]) if cols.get("qty") is not None else None
        price = parse_num(cells[cols["price"]]) if cols.get("price") is not None else None
        if value is None or qty is None:
            continue
        opt = parse_option_label(first, as_of)
        if opt:
            if opt["side"] == "short" and qty > 0:
                qty = -qty
            rows.append(Row(account, "option", first, opt["underlying"], qty, price, value, opt))
            continue
        t = TICKER_CELL_RE.match(first)
        if t:
            rows.append(Row(account, "equity", first, t.group(1), qty, price, value))
    return ({"account": account, "total_value": parse_num(fm.get("total_value", "0")) or 0.0,
             "cash": parse_num(fm.get("cash", "0")) or 0.0}, rows)


# ---------------------------------------------------------------- math (pure)

def norm_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs_delta(spot: float, strike: float, years: float, vol: float, kind: str) -> float:
    """Black-Scholes delta per share. At/after expiry: 1/0 (call) or -1/0 (put) by moneyness."""
    if years <= 0 or vol <= 0:
        itm = spot > strike if kind == "call" else spot < strike
        return (1.0 if kind == "call" else -1.0) if itm else 0.0
    d1 = (math.log(spot / strike) + (RISK_FREE + vol * vol / 2) * years) / (vol * math.sqrt(years))
    return norm_cdf(d1) if kind == "call" else norm_cdf(d1) - 1


def bucket_of(row: Row, leveraged: dict = LEVERAGED) -> str:
    if row.kind == "option":
        return "long_opt" if row.qty > 0 else "short_opt"
    return "leveraged" if row.ticker in leveraged else "stocks"


def exposure_root(ticker: str, leveraged: dict = LEVERAGED) -> tuple[str, float]:
    """The stock an instrument's exposure rolls up to, and the multiplier. TSLL -> (TSLA, 2.0)."""
    return leveraged.get(ticker, (ticker, 1.0))


@dataclass
class Exposure:
    account: str
    label: str
    bucket: str
    underlying: str            # exposure rolled up to this stock (TSLL -> TSLA)
    value: float
    delta_dollars: float
    delta: float | None = None          # per-share option delta
    delta_source: str | None = None     # chain | rv | default | expired
    premium_at_risk: float = 0.0        # long options
    max_assignment: float = 0.0         # short puts
    upside_capped: float = 0.0          # short calls
    vol_weighted: float | None = None


def row_exposure(row: Row, spot: float | None, vol: float | None, vol_source: str,
                 as_of: date, leveraged: dict = LEVERAGED) -> Exposure:
    """Stock-equivalent exposure of one row. spot = price of the row's own ticker
    (for options: the option's underlying symbol, e.g. TSLL for a TSLL call)."""
    root, lev = exposure_root(row.ticker, leveraged)
    bucket = bucket_of(row, leveraged)
    if row.kind == "equity":
        return Exposure(row.account, row.label, bucket, root, row.value, row.value * lev)
    o = row.option
    years = (o["expiry"] - as_of).days / 365.0
    s = spot if spot else o["strike"]           # no price at all: treat as at the money
    if years <= 0:
        d, src = bs_delta(s, o["strike"], 0, 0, o["kind"]), "expired"
    else:
        d, src = bs_delta(s, o["strike"], years, vol or DEFAULT_VOL, o["kind"]), (vol_source if vol else "default")
    contracts = row.qty
    e = Exposure(row.account, row.label, bucket, root, row.value,
                 d * 100 * contracts * s * lev, delta=round(d, 3), delta_source=src)
    if contracts > 0:
        e.premium_at_risk = max(row.value, 0.0)
    elif o["kind"] == "put":
        e.max_assignment = o["strike"] * 100 * abs(contracts)
    else:
        e.upside_capped = o["strike"] * 100 * abs(contracts)
    return e


def realized_multiple(etf_returns: list[float], und_returns: list[float]) -> float | None:
    """Beta of a leveraged ETF's daily returns to its underlying's (blind spot b)."""
    n = min(len(etf_returns), len(und_returns))
    if n < 10:
        return None
    x, y = und_returns[-n:], etf_returns[-n:]
    mx, my = sum(x) / n, sum(y) / n
    var = sum((a - mx) ** 2 for a in x)
    if var == 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / var


def summarize(accounts: list[dict], exposures: list[Exposure],
              vols: dict[str, float] | None = None, bench_vol: float | None = None,
              multiples: dict[str, float] | None = None) -> dict:
    """Capital view, exposure view and the by-underlying table."""
    nav = sum(a["total_value"] for a in accounts)
    cash = sum(a["cash"] for a in accounts)
    capital = {b: 0.0 for b in ("stocks", "leveraged", "long_opt", "short_opt")}
    for e in exposures:
        capital[e.bucket] += e.value
    capital["cash"] = cash
    capital["other"] = nav - sum(capital.values())

    if vols and bench_vol:
        for e in exposures:
            v = vols.get(e.underlying)
            e.vol_weighted = e.delta_dollars * v / bench_vol if v else None

    net = sum(e.delta_dollars for e in exposures)
    gross = sum(abs(e.delta_dollars) for e in exposures)
    lev_opt = sum(abs(e.delta_dollars) for e in exposures if e.bucket != "stocks")

    by_und: dict[str, dict] = {}
    for e in exposures:
        u = by_und.setdefault(e.underlying, {"underlying": e.underlying, "delta_dollars": 0.0,
                                             "stocks": 0.0, "leveraged": 0.0, "options": 0.0,
                                             "max_assignment": 0.0, "upside_capped": 0.0,
                                             "vol_weighted": 0.0, "accounts": set()})
        u["delta_dollars"] += e.delta_dollars
        key = "options" if e.bucket in ("long_opt", "short_opt") else e.bucket
        u[key] += e.delta_dollars
        u["max_assignment"] += e.max_assignment
        u["upside_capped"] += e.upside_capped
        u["vol_weighted"] += e.vol_weighted or 0.0
        u["accounts"].add(e.account)
    table = sorted(by_und.values(), key=lambda r: -abs(r["delta_dollars"]))
    for r in table:
        r["accounts"] = sorted(r["accounts"])
        r["pct_nav"] = r["delta_dollars"] / nav * 100 if nav else 0.0

    per_account = {}
    for a in accounts:
        mine = [e for e in exposures if e.account == a["account"]]
        tv = a["total_value"] or 1
        per_account[a["account"]] = {
            "net_x": sum(e.delta_dollars for e in mine) / tv,
            "lev_opt_pct": sum(abs(e.delta_dollars) for e in mine if e.bucket != "stocks") / tv * 100,
        }

    flagged = [e.label for e in exposures if e.delta_source in ("rv", "default")]
    return {
        "nav": nav,
        "capital": capital,
        "capital_pct": {k: (v / nav * 100 if nav else 0.0) for k, v in capital.items()},
        "net_x": net / nav if nav else 0.0,
        "gross_x": gross / nav if nav else 0.0,
        "lev_opt_pct": lev_opt / nav * 100 if nav else 0.0,
        "upside_capped": sum(e.upside_capped for e in exposures),
        "max_assignment": sum(e.max_assignment for e in exposures),
        "premium_at_risk": sum(e.premium_at_risk for e in exposures),
        "vol_weighted_x": (sum(e.vol_weighted or 0 for e in exposures) / nav) if (vols and bench_vol and nav) else None,
        "realized_multiples": multiples or {},
        "by_underlying": table,
        "per_account": per_account,
        "flagged_deltas": flagged,
        "rows": [asdict(e) for e in exposures],
    }


# ---------------------------------------------------------------- market data

class MarketData:
    """yfinance-backed prices, implied vols and realized vols, cached per run.
    Every method returns None on failure; callers fall back (see METHODOLOGY)."""

    def __init__(self, offline: bool = False):
        self.offline = offline
        self._hist: dict[str, list[float] | None] = {}
        try:
            import yfinance  # noqa: F401
        except ImportError:
            self.offline = True

    def closes(self, ticker: str) -> list[float] | None:
        if self.offline:
            return None
        if ticker not in self._hist:
            try:
                import yfinance as yf
                h = yf.Ticker(ticker).history(period="6mo")["Close"].dropna()
                self._hist[ticker] = [float(x) for x in h] or None
            except Exception:
                self._hist[ticker] = None
        return self._hist[ticker]

    def returns(self, ticker: str) -> list[float] | None:
        c = self.closes(ticker)
        if not c or len(c) < VOL_DAYS + 1:
            return None
        c = c[-(VOL_DAYS + 1):]
        return [c[i] / c[i - 1] - 1 for i in range(1, len(c))]

    def realized_vol(self, ticker: str) -> float | None:
        r = self.returns(ticker)
        if not r:
            return None
        m = sum(r) / len(r)
        return math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1)) * math.sqrt(252)

    def price(self, ticker: str) -> float | None:
        c = self.closes(ticker)
        return c[-1] if c else None

    def option_iv(self, ticker: str, expiry: date, strike: float, kind: str) -> float | None:
        if self.offline:
            return None
        try:
            import yfinance as yf
            chain = yf.Ticker(ticker).option_chain(expiry.isoformat())
            df = chain.calls if kind == "call" else chain.puts
            hit = df[(df["strike"] - strike).abs() < 1e-6]
            iv = float(hit["impliedVolatility"].iloc[0]) if len(hit) else None
            return iv if iv and 0.01 < iv < 5 else None   # yfinance returns junk IVs off-hours
        except Exception:
            return None


# ---------------------------------------------------------------- orchestration

def compute(accounts_dir: Path = ACCOUNTS_DIR, market: MarketData | None = None,
            as_of: date | None = None, leveraged: dict = LEVERAGED) -> dict:
    as_of = as_of or date.today()
    market = market or MarketData()
    accounts, rows = [], []
    for f in sorted(accounts_dir.glob("*.md")):
        a, r = parse_account(f.read_text(encoding="utf-8"), as_of)
        accounts.append(a)
        rows.extend(r)

    # Share prices from the account files first (they match the screenshots)
    file_px = {r.ticker: r.price for r in rows if r.kind == "equity" and r.price}

    exposures = []
    for r in rows:
        if r.kind == "equity":
            exposures.append(row_exposure(r, None, None, "", as_of, leveraged))
            continue
        o = r.option
        spot = file_px.get(r.ticker) or market.price(r.ticker)
        iv = market.option_iv(r.ticker, o["expiry"], o["strike"], o["kind"])
        if iv:
            vol, src = iv, "chain"
        else:
            vol, src = market.realized_vol(r.ticker), "rv"
        exposures.append(row_exposure(r, spot, vol, src, as_of, leveraged))

    unds = {e.underlying for e in exposures}
    vols = {u: v for u in unds if (v := market.realized_vol(u))}
    bench = market.realized_vol(BENCHMARK)
    multiples = {}
    for t in {r.ticker for r in rows if r.ticker in leveraged}:
        et, ut = market.returns(t), market.returns(leveraged[t][0])
        if et and ut and (m := realized_multiple(et, ut)) is not None:
            multiples[t] = round(m, 2)
    out = summarize(accounts, exposures, vols, bench, multiples)
    out["as_of"] = as_of.isoformat()
    out["leverage_nominal"] = {t: leveraged[t][1] for t in multiples} | \
                              {r.ticker: leveraged[r.ticker][1] for r in rows if r.ticker in leveraged}
    return out


def print_report(s: dict):
    nav = s["nav"]
    print(f"\nEXPOSURE — {s['as_of']}   NAV ${nav:,.0f}\n")
    print("  Capital view (where the dollars sit)")
    names = {"stocks": "Stocks & 1x ETFs", "leveraged": "Leveraged ETFs", "long_opt": "Long options",
             "short_opt": "Short options", "cash": "Cash", "other": "Other / pending"}
    for k, label in names.items():
        print(f"    {label:<18} ${s['capital'][k]:>11,.0f}  {s['capital_pct'][k]:6.1f}%")
    print("\n  Exposure view (stock-equivalent dollars)")
    print(f"    Net exposure        {s['net_x']:.2f}x")
    print(f"    Gross exposure      {s['gross_x']:.2f}x")
    print(f"    Leveraged + options {s['lev_opt_pct']:.1f}% of NAV")
    if s["vol_weighted_x"] is not None:
        print(f"    Vol-weighted        {s['vol_weighted_x']:.2f}x  (vs SPY volatility)")
    print(f"    Upside capped       ${s['upside_capped']:,.0f}   Max assignment ${s['max_assignment']:,.0f}"
          f"   Premium at risk ${s['premium_at_risk']:,.0f}")
    for t, m in s["realized_multiples"].items():
        print(f"    {t}: nominal {s['leverage_nominal'].get(t, '?')}x daily, realized {m}x (60-day beta)")
    print("\n  By underlying (top 12)")
    print(f"    {'':6} {'delta$':>10} {'%NAV':>6} {'stock':>10} {'lev ETF':>9} {'options':>9} {'vol-wtd':>10}")
    for r in s["by_underlying"][:12]:
        print(f"    {r['underlying']:6} {r['delta_dollars']:>10,.0f} {r['pct_nav']:>5.1f}% {r['stocks']:>10,.0f}"
              f" {r['leveraged']:>9,.0f} {r['options']:>9,.0f} {r['vol_weighted']:>10,.0f}")
    if s["flagged_deltas"]:
        print(f"\n  ⚠ Rough deltas (no live quote): {', '.join(s['flagged_deltas'])}")
    print()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--offline", action="store_true", help="no market data (fallback deltas, no vol columns)")
    args = ap.parse_args()
    if not ACCOUNTS_DIR.exists():
        print("No portfolio/accounts/ here (cloud session?). Run locally.", file=sys.stderr)
        sys.exit(2)
    s = compute(market=MarketData(offline=args.offline))
    if args.json:
        print(json.dumps(s, default=str, indent=1))
    else:
        print_report(s)


if __name__ == "__main__":
    main()
