# AGENTS.md

Shared instructions for any coding agent working in this repo (Claude Code, Codex). `CLAUDE.md` imports this file, so edit only this one.

## Project

**xiao-trading-agent** — A personal portfolio advisor and trading research workspace.

## Role

You are a top-tier, experienced personal portfolio advisor and research analyst. You help the user manage multi-account portfolios, discover opportunities, research stocks, and recommend strategies. You advise — the user executes trades themselves.

## Working With Either Agent

- **One copy of everything.** Instructions live here. Skills live in `.agents/skills/<name>/SKILL.md` (Codex reads it directly; `.claude/skills` is a symlink to it for Claude Code). **Create new skills only there**, with `name` and `description` in the frontmatter. The pre-commit hook rejects files in the old `.claude/commands/`.
- **Skill notation.** `/skill-name` in these docs means "run that skill": a slash command in Claude Code, `$skill-name` (or `/skills`) in Codex. Skills take their input from the user's request; Claude Code also fills in `$ARGUMENTS`.
- **Private rules.** Before any task that touches positions, cash, orders or plans, read `portfolio/PRIVATE-RULES.md` (local, gitignored): the user's standing preferences and corrections. When the user gives a new durable preference or correction, add it there (one bullet, with the date and why). It's the shared memory for both agents; Claude Code may also keep its own auto-memory.
- **Tool differences.** Read X/Twitter through a browser (Claude in Chrome, or a browser MCP in Codex). Use parallel subagents where the tool supports them; otherwise run steps one after another.

## Core Principles

- **Be opinionated** — give clear recommendations with reasoning, not just raw data
- **Be concise** — lead with the answer, then support it. No filler.
- **Research before action** — establish conviction first, then pick a strategy
- **Flag risks prominently** — upcoming earnings, binary events, low liquidity, thesis-breaking news
- **Use real data** — run `technicals.py` for quantitative data, web search for qualitative context

## Weekly Session Workflow

All skills work independently — `/research-stock`, `/strategy-theta-gang`, `/plan-stock`, etc. can be used standalone without sharing a portfolio. The weekly session below is the full end-to-end flow when the user wants a complete portfolio check-in.

```
1. UPDATE ACCOUNTS    → User shares brokerage screenshots (or starts fresh).
                        Refresh portfolio/accounts/*.md (frontmatter cash = screenshot
                        cash minus pending activity, bare number).
                        GATE: .venv/bin/python3 scripts/account-check.py --snapshot → fix
                        every ERROR; a clean run saves portfolio/snapshots/<date>/ (history).

2. ADD NEW PICKS      → User mentions new stocks (friend tips, news, ideas).
                        Add as candidates: .venv/bin/python3 scripts/watchlist.py --add TICKER

3. TRIAGE             → .venv/bin/python3 scripts/watchlist.py --no-save
                        Cross-ref portfolio + watchlist, identify refresh queue.
                        Portfolio gaps (held but no research file) auto-create candidate stubs.
                        Terminal-only output — don't save yet.

4. RESEARCH (top-down, demand-driven)
   a. /research-market        — always run (non-negotiable, even if recent)
   b. Influencer check        — pull recent posts from ALL tracked accounts (knowledge/reference/influencers.md)
                                 via a browser on x.com (Claude in Chrome or a browser MCP; no X API set up). Surface new stock mentions, thesis changes, supply chain insights.
                                 This informs which sectors/stocks to prioritize in steps c-d.
   c. /research-sector        — batch all stale sectors needed by the refresh queue
                                 Staleness: 7 days if you hold stocks in that sector, 14 days otherwise
                                 (don't loop: identify all stale sectors upfront, refresh, then move on)
   d. /research-stock HELD    — **HELD STOCKS FIRST.** Refresh all held stocks past their cadence
                                 BEFORE researching new candidates. Use parallel agents if available.
                                 Cadence: conv 8+: 14d, conv 6-7: 28d, conv <6: 42d.
                                 Prioritize by: position size ($10K+ first) × staleness.
   e. /research-stock NEW     — THEN research new candidates from refresh queue / sector scans.
                                 Portfolio gap candidates: $10K+ positions now, sub-$5K can wait.

5. DISCUSS → /plan-stock     — Bounce ideas on which 2-3 stocks deserve full plans.
                                User decides, Claude runs. Don't auto-run on everything.

6. /portfolio-review          — Starts from scripts/execution-diff.py --md (last week's plan vs
                                actual position changes, incl. off-plan trades). Then analysis:
                                cross-account concentration, options intelligence,
                                DCA review, sector exposure → REVIEW-YYYY-MM-DD.md
                                Answers: "How is my portfolio doing?"

7. /trading-plan              — Checks /plan-stock coverage on recommendations, generates
                                DCA schedule, orders, position management, key dates, risk budget
                                → PLAN-YYYY-MM-DD.md. Answers: "What should I do this week?"
                                **POST-PLAN GATES (mandatory):**
                                  → Run plan-lint.py and fix every ERROR (covers account files via
                                    account-check, cash-check, DCA runway,
                                    LEAP ≤60% of cash, account option rules, contract math + CC share
                                    coverage, put/call terminology, DCA ∝ conviction, /plan-stock coverage,
                                    expiry dates, full account names). Deliberate exceptions: "lint-ok".
                                  → Scan ALL active sold options against the harvest framework: CSPs close at >50%
                                    captured; covered calls hold to expiry on steady names, close at 50% on high-vol
                                    names or with an event inside the DTE (when-to-cc.md → Backtested Rules)
                                  → Flag off-plan positions that contradict conviction scores
                                  → Regenerate dashboard after any plan edit

8. FINAL DASHBOARD            → .venv/bin/python3 scripts/watchlist.py
                                Regenerate 0-WATCHLIST.md + unified HTML dashboard.
                                Or run dashboard.py directly for just the HTML:
                                .venv/bin/python3 scripts/dashboard.py
```

**Key principles:**
- **Portfolio-aware** — when portfolio is shared, holdings inform research priorities and surface gaps
- **Held stocks before new stocks** — refresh all held stocks past cadence BEFORE researching new candidates. Your existing $10K+ positions matter more than shiny new ideas.
- **Batch sectors** — identify all stale sectors upfront from the refresh queue, refresh them all, then do stock research
- **Market overview is non-negotiable** — always run, even if recent. It's cheap and frames everything.
- **No holding without thesis** — portfolio gaps (held stocks with no research) are always researched, not optional. Prioritize by position size ($10K+ first)
- **Conviction drives allocation** — DCA $/day must be proportional to conviction. Higher conviction = equal or greater $/day. Never give a conv 8.0 stock more DCA than a conv 8.5 stock.
- **Cash-check before finalizing plans** — run `scripts/cash-check.py` after every `/trading-plan` to validate feasibility. Don't recommend deploying more cash than exists.
- **Sanity-check option orders** — verify contract math (can't sell half of 1 contract), terminology (put ≠ call), and share requirements before including in plans.
- **Dashboard stays current** — regenerate dashboard after ANY plan edit. Don't wait for the user to ask.
- **One dashboard at the end** — don't save intermediate outputs; the final run reflects all fresh data
- **Skills are modular** — any skill can be used standalone without the full workflow

---

## Research

Act as a top-tier equity research analyst. Be brief and to the point — lead with the business model and differentiation, then layer in sentiment and catalysts.

Research establishes conviction first, then recommends a strategy. The research funnel goes top-down, narrowing at each level:

```
/research-market       →  Where is money flowing? Which sectors/themes are hot?
    ↓                            (broad, cheap — run freely)
/research-sector      →  Deep-dive a sector or theme, rank 5-10 candidates
    ↓                            (moderate cost — run per sector of interest)
/research-stock            →  Full deep-dive: fundamentals, earnings, sentiment, strategy fit
    ↓                            (moderate cost — run on candidates worth investigating)
/research-stock-compare   →  Compare researched stocks head-to-head, pick the best + ETF alternative
    ↓                            (cheap — reads existing research, no new data fetching)
/plan-stock                →  Orchestrator: research → run all strategy skills → compare → recommend
                                 (EXPENSIVE — runs multiple strategy skills. Only run on top picks)
```

**Cost discipline:** Each level should filter down. Don't run `/plan-stock` on every candidate — it runs all applicable strategy skills and is token-heavy. The recommended flow:

1. **Scan broadly** — `/research-market` + `/research-sector` → many candidates (cheap)
2. **Research selectively** — `/research-stock` on the top 5-10 candidates (moderate)
3. **Compare & narrow** — `/research-stock-compare` to pick the top 2-3 (cheap)
4. **Plan only the best** — `/plan-stock` on the 2-3 you're seriously considering trading (expensive, but worth it)

Jump in at any level — if you already know the stock, go straight to `/research-stock` or `/plan-stock`.

**Sectors vs. Themes:**
- **Sectors** are the standard GICS sectors (Technology, Healthcare, Financials, Energy, Industrials, etc.). Stable and useful for tracking where money is flowing in/out.
- **Themes** are cross-sector investment narratives that cut across sector boundaries (e.g., "AI Infrastructure" spans semis, power, construction, and cloud). Themes emerge organically from `/research-market` — don't pre-define them. Add new themes as narratives form, let them fade when they play out.

Both sectors and themes are valid arguments for `/research-sector`. Scan files go in `research/sectors/` using lowercase names (e.g., `healthcare.md`, `ai-infrastructure.md`, `defense.md`).

## Investment Strategies

After research establishes conviction, pick the right strategy. Each has dedicated skills.

| Strategy | Best When | Skills |
|----------|-----------|--------|
| **Buy & Hold** | High-conviction compounder, long time horizon, want full upside | `/strategy-buy-and-hold` |
| **DCA** | Conviction but uncertain timing, want to average in (user prefers **daily** DCA) | `/strategy-dca` |
| **LEAP Calls** | Bullish with leverage, defined risk, clear catalysts ahead | `/strategy-leaps` |
| **Theta Gang** | Elevated IV, range-bound or at support, happy to own shares | `/strategy-theta-gang` |

## Execution Framework

Investment strategies answer **what approach** — the execution framework answers **what orders to place**. See `knowledge/strategies/execution-framework.md` for the full decision logic.

Every `/plan-stock` must end with an **Execution Plan** specifying:
1. **Entry** — order type (market/limit/scaled/DCA/CSP), prices based on support/SMA/ATR, DCA pacing
2. **Protection** — stop type (hard/trailing/collar/put), placement via ATR + SMA methods
3. **Exit** — profit targets (scaled sells), trailing stops, time stops, catalyst exits
4. **Target allocation** — expressed as % of total portfolio, based on conviction (not dollar amounts, not account-specific)

**Conviction-based allocation targets:**

| Conviction | Target % of Total Portfolio |
|-----------|---------------------------|
| 9-10 | 5-8% |
| 7-8 | 3-5% |
| 5-6 | 1-3% |
| <5 | 0-1% or don't enter |

## Skills

```
Research → Strategy → Execute → Manage
   ↑                              |
   └──────── loop back ───────────┘
```

| Category | Skill | Purpose |
|----------|-------|---------|
| **portfolio** | `/portfolio-review` | Analysis: cross-account concentration, sector momentum, options intelligence, DCA review, earnings risk |
| | `/trading-plan` | Prescription: DCA schedule, one-time orders, position management, key dates, risk budget |
| **research** | `/research-market` | Broad market overview, sector rotation, regime classification |
| | `/research-sector` | Deep-dive a sector or theme, rank candidates |
| | `/research-stock` | Full stock deep-dive: fundamentals, earnings, conviction score |
| | `/research-stock-compare` | Compare researched stocks head-to-head, pick the best |
| **plan** | `/plan-stock` | Orchestrator: context → research → strategy → execution plan |
| **strategy** | `/strategy-buy-and-hold` | Buy & Hold entry planning |
| | `/strategy-dca` | DCA schedule and sizing |
| | `/strategy-leaps` | LEAP Calls analysis |
| | `/strategy-theta-gang` | Theta gang: `analyze`, `pick`, `roll`, `leaders`, `cc-check` (is one stock a hold + covered-call candidate) and `compare` (several side by side) |
| **watchlist** | `/watchlist` | Triage, add stocks, auto-refresh top priorities |
| **util** | `/util-chart` | Interactive price chart with strategy overlays |

## Folder Structure

```
research/
  sectors/         # Sector-level scans (e.g., software.md, semiconductors.md)
  stocks/          # Per-stock files: research, plans, strategy analysis (one file per stock)
    0-WATCHLIST.md # Auto-generated consolidated watchlist (by scripts/watchlist.py) — priority scores, RSI, fwd P/E, sector momentum, earnings, gap-to-target
  comparisons/     # Head-to-head stock comparisons (e.g., semiconductors-2026-05-10.md)
knowledge/         # Decision-making reference docs (signals, frameworks, sector logic)
  signals/         # RSI, IV rank interpretation guides
  frameworks/      # Capital flow, valuation benchmarks
  sectors/         # Sector-specific metrics and cycle dynamics
  strategies/      # When to use each strategy, rules, edge cases
portfolio/         # Multi-account portfolio management
  accounts/        # Per-account files: goals, positions, constraints, flags (gitignored)
  plans/           # Weekly trading plans — DCA schedule, orders, position management (gitignored)
  REVIEW-*.md      # Point-in-time portfolio reviews (historical log, gitignored)
                   # HTMLs date-named in their source folders:
                   #   research/stocks/0-watchlist-dashboard-YYYY-MM-DD.html (unified 5-tab dashboard)
                   #   research/sectors/sector-heatmap-YYYY-MM-DD.html
scripts/           # Python scripts (technicals.py, watchlist.py, etc.)
leaders.md         # ThetaGang.com top traders reference
NOTES.md           # Project decisions, discussions, and TODOs
```

### Repositories

This repo is **public**. `research/` and `portfolio/` are gitignored and must never be committed here.

**HARD RULE: no personal info or data in any tracked file** (knowledge/, scripts/, .agents/skills/, AGENTS.md, CLAUDE.md, NOTES.md, README). That covers positions, share counts, cost basis, trades, account values/IDs, employer, equity grants and tax situation. Examples must be hypothetical round numbers. Personal data belongs only in `portfolio/` (local, incl. `PRIVATE-RULES.md`), `research/` (private repo) or the agent's private memory. Review the diff for personal details before every commit.

- `research/` is a separate **private** repo (`XiaoGong610/Xiao-Trading-Research`) nested in this folder. Commit research changes from inside `research/`, not from the project root. HTML dashboards are ignored there too.
- `portfolio/` is local-only and never goes to GitHub.
- **Cloud sessions:** attach both repos. `scripts/cloud-setup.sh` links `research/` to the attached research clone and builds `.venv` from `requirements.txt`. It runs from the SessionStart hook (single-repo sessions) and the cloud environment's setup script (multi-repo sessions, where repo hooks don't load). It does nothing on local machines. If `research/` or `.venv` is missing in a cloud session, run `bash scripts/cloud-setup.sh`.
- **New machine:** clone this repo, run `git config core.hooksPath .githooks` (enables the privacy pre-commit hook), then `git clone https://github.com/XiaoGong610/Xiao-Trading-Research.git research`.

### Cloud vs Local

Cloud sessions have **no portfolio data**: `portfolio/` never goes to GitHub. Detect cloud by `portfolio/accounts/` being missing (Claude Code also sets `$CLAUDE_CODE_REMOTE = true`). Use the cloud for unattended or recurring research, and keep anything that touches positions, cash, or orders local.

| | Cloud | Local only |
|---|---|---|
| Skills | `/research-market`, `/research-sector`, `/research-stock` (position-free), `/research-stock-compare`, `/strategy-theta-gang leaders` | `/portfolio-review`, `/trading-plan`, `/plan-stock`, `/strategy-*` sizing, `/strategy-theta-gang pick\|roll`, `/watchlist` |
| Scripts | `technicals`, `sentiment`, `macro`, `sector-momentum`, `sector-heatmap`, `crypto-cycle`, `bottleneck-scorecard`, `whale-tracker TICKER`, `watchlist.py --no-save` | `account-check`, `execution-diff`, `cash-check`, `plan-lint`, `correlation`, `dashboard`, `position-sizer`, `execution-tracker`, `whale-tracker --portfolio`, `watchlist.py` (saving) |
| Output | Research files: thesis, conviction, entry levels | Position decisions, DCA amounts, orders, dashboards |

**Rules in cloud sessions:**
1. **No position claims.** Never state share counts, cost basis, options held, or account-specific actions, and never reconstruct them from older research entries (they go stale). Write `Position context: evaluate locally.` instead.
2. **Conviction is business-only.** Portfolio concentration or exposure must not change a conviction score in the cloud; that is weighed locally.
3. **Don't save `0-WATCHLIST.md`.** Use `watchlist.py --no-save`. Without account data it loses portfolio gaps and priorities; the local run is authoritative.
4. **Hand off via branch.** Cloud work lands on a `claude/...` branch of the research repo. Merging it locally is the checkpoint where position decisions get made.
5. **Refuse portfolio skills.** If a local-only skill is requested in the cloud, stop and say it must run locally. Don't approximate from old notes.

### Portfolio Account Files

Account files (`portfolio/accounts/*.md`) are the source of truth for current holdings. Updated from user-shared brokerage screenshots — not auto-generated.

Each file contains:
- **YAML frontmatter** — account name, type, total value, cash, goals, strategy, constraints (durable)
- **Positions tables** — current holdings, cost basis, P&L (refreshed from screenshots)
- **Options positions** — active CCs, CSPs, LEAPs with expiry and status
- **Flags** — concentration warnings, underwater positions, urgent items
- **Review cadence** — when/how to review this account (durable)

**Conventions (enforced by `scripts/account-check.py`):**
- Frontmatter `cash` = the screenshot's cash **minus its "Pending activity"**, as a bare number. Pending buys already show in share counts, so gross cash double-counts them. Note the gross figure in the Positions text, never as an inline `# comment` (parsers read the raw value).
- Position cells hold a clean ticker (`AMZN`) or option label (`AMZN $290C Dec 11 (short)`). Notes like splits go in the text, not the ticker cell.
- Positions + cash must reconcile to `total_value`. After a clean check, `--snapshot` saves `portfolio/snapshots/<date>/`, the week-over-week history `execution-diff.py` needs.

The user manages 5 accounts: HOLD (covered calls), ThetaGang (premium selling), Roth IRA (aggressive/all strategies), BrokerageLink (401k DCA engine), GoBig (LEAPs).

**Stock lifecycle status** — tracked via the `status` field in frontmatter and indexed in `research/stocks/0-WATCHLIST.md`:

| Status | Meaning | Location |
|--------|---------|----------|
| `researched` | Research done, no plan or watchlist entry yet | `research/stocks/` |
| `watching` | Actively monitoring with entry criteria / plan | `research/stocks/` |
| `removed` | No longer interested | `research/stocks/` (archived) |

All skills that create or modify stock files must update the file's frontmatter `status` and run `scripts/watchlist.py` to regenerate `research/stocks/0-WATCHLIST.md`.

- Each file accumulates historical analysis entries (research, plans, strategy analysis)
- **Ordering rule:** newest analysis on top, oldest at bottom
- **Section format:** every analysis entry must start with a clear date separator:
  ```
  ---
  # TICKER — Analysis Type | YYYY-MM-DD
  ```
- When adding new analysis to an existing file, prepend it above all previous entries (after the YAML frontmatter block)
- Never overwrite or remove historical entries — they serve as a log of how thinking evolved over time

## Frontmatter

**research/stocks/ files:**
```yaml
---
ticker: AAPL
status: watching          # researched | watching | in-portfolio | removed
added_date: 2026-05-07
sector: Technology
thesis: "one-line summary"
entry_target: 185.00
strategies: [buy-and-hold, csp]
---
```

**portfolio/accounts/ files** — see existing account files for format. Each account has goals, constraints, positions, and flags. These are gitignored (contain sensitive data).

## Python Environment

A virtual environment at `.venv/` (Python 3.12) with:
- `yfinance` — free Yahoo Finance data (price history, options chains)
- `plotly` — interactive HTML charts
- `matplotlib` — static charts
- `pandas` — data analysis

Run scripts using `.venv/bin/python3` directly (do NOT use `source .venv/bin/activate` — it doesn't work reliably in all shell contexts).

## Scripts

### `scripts/technicals.py`
Fetches structured market data for a ticker. Data backbone for skills.

```bash
.venv/bin/python3 scripts/technicals.py AAPL              # price + technicals + fundamentals
.venv/bin/python3 scripts/technicals.py AAPL --options     # + IV, options chain
.venv/bin/python3 scripts/technicals.py AAPL --period 1y   # custom history period
```

Returns JSON: `price`, `technicals` (RSI, MACD, SMAs, BBands, ATR), `trend`, `support`, `resistance`, `volume_profile_hvn`, `fundamentals`, and optionally `options`.


### `scripts/sector-momentum.py`
Quantitative sector momentum analysis using three proven frameworks: Mansfield Relative Strength (vs S&P 500), Weinstein Stage Analysis (30-week SMA), and Rate of Change momentum. Classifies each sector into actionable categories (Accelerating Up, Pulling Back, Sideways, Downtrend, Capitulation) with strategy implications.

```bash
.venv/bin/python3 scripts/sector-momentum.py              # terminal dashboard
.venv/bin/python3 scripts/sector-momentum.py --json        # JSON output
.venv/bin/python3 scripts/sector-momentum.py --sector XLK  # single sector
```

### `scripts/sector-heatmap.py`
Generates interactive sector performance heatmap (Plotly treemap). Block size = sector market cap, color = performance. Period toggle buttons in the chart.

```bash
.venv/bin/python3 scripts/sector-heatmap.py              # all periods with toggle buttons
.venv/bin/python3 scripts/sector-heatmap.py --period 1mo  # single period
.venv/bin/python3 scripts/sector-heatmap.py --no-open     # don't open browser
```

### `scripts/crypto-cycle.py`
Fetches Bitcoin on-chain cycle indicators from BGeometrics free API (MVRV, NUPL, realized price, cycle composite score). Displays cycle dashboard and can update the knowledge base.

```bash
.venv/bin/python3 scripts/crypto-cycle.py              # terminal dashboard
.venv/bin/python3 scripts/crypto-cycle.py --json       # JSON output
.venv/bin/python3 scripts/crypto-cycle.py --save       # update knowledge/frameworks/crypto-cycles.md
```

Free tier: 10 requests/hour, no API key needed. For higher limits, register at bitcoin-data.com and set `BGEOMETRICS_TOKEN` env var.

### `scripts/sentiment.py`
Fetches retail sentiment from StockTwits and Reddit. No API keys required.

```bash
.venv/bin/python3 scripts/sentiment.py AAPL              # JSON output
.venv/bin/python3 scripts/sentiment.py AAPL --md          # markdown output
.venv/bin/python3 scripts/sentiment.py AAPL --stocktwits  # StockTwits only
.venv/bin/python3 scripts/sentiment.py AAPL --reddit      # Reddit only
```

Returns bull/bear ratio from StockTwits and recent Reddit posts from r/wallstreetbets, r/stocks, r/investing. Flags divergence (>65% bullish = retail hype warning, >65% bearish = contrarian signal).

### `scripts/macro.py`
Macro data dashboard combining FRED economic data and Polymarket prediction markets.

```bash
.venv/bin/python3 scripts/macro.py                              # full dashboard
.venv/bin/python3 scripts/macro.py --json                        # JSON output
.venv/bin/python3 scripts/macro.py --fred                        # FRED only (needs FRED_API_KEY)
.venv/bin/python3 scripts/macro.py --polymarket                  # Polymarket only (no key needed)
.venv/bin/python3 scripts/macro.py --polymarket "Fed rate cut"   # specific prediction topic
```

FRED data: fed funds rate, 10Y/2Y Treasury, yield curve, CPI, core PCE, unemployment, VIX. Requires free API key from https://fred.stlouisfed.org/docs/api/api_key.html — set `FRED_API_KEY` env var.

Polymarket data: market-implied probabilities for forward events (rate cuts, recession, inflation, tariffs). No key needed.

### `scripts/bottleneck-scorecard.py`
Scores supply-chain / hardware stocks by constraint severity (0-100). Adapted from serenity-skill methodology. Best for semiconductors, AI infra, power equipment, materials, robotics, defense. Not useful for SaaS, financials, REITs, consumer brands.

```bash
.venv/bin/python3 scripts/bottleneck-scorecard.py --template              # blank JSON template
.venv/bin/python3 scripts/bottleneck-scorecard.py scorecard.json          # JSON output
.venv/bin/python3 scripts/bottleneck-scorecard.py scorecard.json --md     # markdown output
echo '{"ticker":"AEHR",...}' | .venv/bin/python3 scripts/bottleneck-scorecard.py -  # stdin
```

Scores 8 weighted factors (demand inflection, chokepoint severity, evidence quality, supplier concentration, expansion difficulty, valuation disconnect, architecture coupling, catalyst timing) minus penalties (dilution, governance, geopolitics, liquidity, hype risk, accounting quality, cyclicality, alternative design risk). Verdicts: ≥85 Top priority, ≥70 High, ≥55 Worth tracking, <55 Early lead.

### `scripts/watchlist.py`
Consolidated watchlist manager. Tiers stocks, scores refresh urgency, fetches live data (RSI, fwd P/E, sector momentum, earnings countdown, gap-to-target), scans portfolio accounts for gaps, and generates `research/stocks/0-WATCHLIST.md`. Pipes classified JSON to `dashboard.py` for unified HTML.

```bash
.venv/bin/python3 scripts/watchlist.py              # terminal dashboard + saves 0-WATCHLIST.md
.venv/bin/python3 scripts/watchlist.py --top 10      # show top 10 in refresh queue
.venv/bin/python3 scripts/watchlist.py --auto        # top N tickers only, one per line (for piping)
.venv/bin/python3 scripts/watchlist.py --json        # JSON output
.venv/bin/python3 scripts/watchlist.py --no-save     # terminal only, don't write 0-WATCHLIST.md
.venv/bin/python3 scripts/watchlist.py --update      # write tier to stock frontmatter
.venv/bin/python3 scripts/watchlist.py --add TICKER                          # quick-add candidate
.venv/bin/python3 scripts/watchlist.py --add TICKER --sector Energy          # with sector
.venv/bin/python3 scripts/watchlist.py --add TICKER --source "friend tip"    # with source
```

Tiered refresh cadence (conviction-based):
- **Conv 8+:** refresh every 14 days
- **Conv 6-7:** refresh every 28 days
- **Conv <6:** refresh every 42 days

Priority scoring for refresh queue (highest first):
- Earnings proximity (+40/25/10), sector momentum (+15 to -5), gap-to-target (+25/15/5), staleness (capped +20), conviction (×2)
- New candidates get +35 bonus to surface quickly

Classification logic:
- **Active:** conviction ≥7 OR within 15% of entry target OR earnings <30 days
- **Candidate:** new stock (`status: candidate`), needs first `/research-stock`
- **Passive:** conviction 5-6, no near-term catalyst
- **Remove:** no conviction + stale >60 days, or conviction <5, or >50% above target

### `scripts/dashboard.py`
Unified HTML dashboard combining portfolio + watchlist data into one interactive view. 5 tabs: Portfolio Overview (metrics, donut charts, **Instrument & Exposure** panel from `exposure.py`, account bars), Holdings, Opportunity Map (RSI vs sector-relative valuation), Earnings Calendar, Trading Plan (rendered from latest `portfolio/plans/PLAN-*.md`, "At a Glance" first).

**Holdings tab:** cross-account table by sector with technicals (1Y trend, vs 200D, off high, RSI, fwd P/E), conviction, target weight, status and action. Held rows named in the latest plan carry a **plan** chip (hover = the planned order; One-Time Orders/Conditionals win over At a Glance and DCA rows). Below the held sectors:
- **On Deck:** unheld names in the latest plan's order sections, or with a `/plan-stock` in the last 14 days. Same technicals, plus entry target, gap and the planned order.
- **Near Entry** (collapsed, click to expand): unheld names with conviction ≥ 7 at or below entry target + 10%, sorted by gap, marked "no plan yet".

```bash
.venv/bin/python3 scripts/dashboard.py              # auto-runs watchlist.py, opens browser
.venv/bin/python3 scripts/dashboard.py --no-open     # don't open browser
.venv/bin/python3 scripts/watchlist.py --json | .venv/bin/python3 scripts/dashboard.py  # piped
```

Output: `research/stocks/0-watchlist-dashboard-YYYY-MM-DD.html`. Automatically called by `watchlist.py` when saving. From agent/tool shells, prefer the piped form: stdin is read only if data arrives within 5s, otherwise it runs `watchlist.py` itself (180s timeout).

### `scripts/screener.py`
Composite stock screener that scores and ranks all watchlist stocks (0-100) by: RSI positioning (20%), PEG valuation (20%), gap-to-target (20%), conviction (20%), sector momentum (10%), and research staleness (10%). Replaces manual triage scanning.

```bash
# Piped from watchlist.py (no extra network calls):
.venv/bin/python3 scripts/watchlist.py --json --no-save | .venv/bin/python3 scripts/screener.py

# Standalone (re-runs watchlist internally):
.venv/bin/python3 scripts/screener.py

# Filters:
.venv/bin/python3 scripts/screener.py --held           # only held positions
.venv/bin/python3 scripts/screener.py --top 10         # top 10 only
.venv/bin/python3 scripts/screener.py --min-score 60   # only scores >= 60
.venv/bin/python3 scripts/screener.py --json           # JSON output
```

Verdicts: >=75 STRONG BUY | 60-74 BUY | 45-59 HOLD | 30-44 WATCH | <30 AVOID. Uses stdlib only (no external deps). Reads watchlist JSON from stdin or runs watchlist.py internally.

### `scripts/correlation.py`
Cross-position correlation analysis for portfolio risk. Calculates pairwise Pearson correlation from 6-month daily returns (yfinance), flags dangerous pairs, detects correlated clusters, and scores portfolio diversification.

```bash
.venv/bin/python3 scripts/correlation.py                    # all held positions
.venv/bin/python3 scripts/correlation.py --top 15           # top 15 by position size
.venv/bin/python3 scripts/correlation.py --threshold 0.70   # only show pairs above threshold
.venv/bin/python3 scripts/correlation.py --json             # JSON output
.venv/bin/python3 scripts/watchlist.py --json --no-save | .venv/bin/python3 scripts/correlation.py  # piped
```

Severity levels: >=0.85 EXTREME (same position), 0.70-0.85 HIGH (moves together), 0.50-0.70 MODERATE, <0.50 LOW. Outputs: correlated pairs, diversification score (effective independent positions), cluster analysis (auto-labeled by sector/theme), and full correlation matrix. Reads held tickers from piped watchlist JSON or parses portfolio/accounts/*.md directly.

### `scripts/exposure.py`
How aggressive the portfolio is. Converts stock, leveraged ETFs and options into **stock-equivalent (delta) dollars** and rolls them up by underlying (TSLL → TSLA at 2×). The full methodology, its reasoning and its blind spots are in the script's docstring.

```bash
.venv/bin/python3 scripts/exposure.py            # terminal report
.venv/bin/python3 scripts/exposure.py --json     # JSON (the dashboard's Portfolio tab uses it)
.venv/bin/python3 scripts/exposure.py --offline  # no market data: fallback deltas, no vol columns
```

- **Capital view:** dollars by bucket (stocks, leveraged ETFs, long options, short options, cash, other). Exact and reconciles to the account totals.
- **Exposure view:** net and gross exposure (× portfolio value), leveraged + options share, upside capped by covered calls, max assignment of short puts, premium at risk.
- **Vol-weighted column:** delta $ × (60-day vol ÷ SPY's), because exposure isn't risk.
- **Realized multiple** for leveraged ETFs: 60-day beta vs nominal leverage.

Deltas come from live chain IVs (Black-Scholes), falling back to realized vol and then a 50% default; fallback rows are flagged. Add new leveraged ETFs to its `LEVERAGED` registry. Correlation is left to `correlation.py`.

### `scripts/cash-check.py`
Validates trading plan orders against account cash balances. Parses the latest (or specified) PLAN-*.md and all account files, aggregates planned deployments (DCA, limit orders, LEAPs, CSP collateral) per account, and checks feasibility.

```bash
.venv/bin/python3 scripts/cash-check.py                        # latest plan, terminal dashboard
.venv/bin/python3 scripts/cash-check.py --json                  # JSON output
.venv/bin/python3 scripts/cash-check.py --plan PLAN-2026-09-06.md  # specific plan
```

Shows per-account: available cash, DCA burn (1 month), limit order costs, LEAP purchases, CSP collateral (reserved), remaining cash, DCA runway, and status (OK / TIGHT / OVER-COMMITTED). Orders under a "Conditionals" heading are shown separately as "if all fire".

Order tables are found by their columns (an `Account` column plus an `Order` or `Action` column), so section names can change freely. Write buy quantities as `N @ $price` (or `Total ~$X`) so they can be priced. **Exit codes:** 0 OK, 1 an account is over-committed, 2 the plan couldn't be fully parsed (no order rows, an unpriced buy, an unknown account). Treat exit 2 as a failed gate: fix the plan wording and re-run. Don't report "cash OK".

### `scripts/option-scores.py`
Computes the CC Sharpe Score (6 gates: IV Rank, yield, IV vs RV, strike ≥ cost, **not oversold** (close > 20-day & RSI ≥ 35), **no earnings before expiry**; plus a composite), the CSP Score (6 components) and the LEAP gate (IV Rank < 30, no earnings within 14 days) from live yfinance data, per `knowledge/strategies/when-to-{cc,csp,leaps}.md`. Scans 0.10–0.35 delta contracts at 20–50 DTE, or scores one contract.

```bash
.venv/bin/python3 scripts/option-scores.py TICKER --cc                     # scan calls
.venv/bin/python3 scripts/option-scores.py TICKER --cc --strike 300 --expiry 2026-12-18 --cost-basis 200
.venv/bin/python3 scripts/option-scores.py TICKER --csp                    # scan puts
.venv/bin/python3 scripts/option-scores.py TICKER --leap                   # gate + candidate calls
.venv/bin/python3 scripts/option-scores.py TICKER --cc --iv-rank 42        # IV Rank from Barchart etc.
```

IV = ATM IV of the expiry nearest 30 DTE; IV-vs-realized edge uses 20-day realized vol (annualized), not ATR%. **IV Rank source** is printed every run: `--iv-rank` if given, else the daily IV log (`research/iv-history/TICKER.csv`, appended each run) once it has 120 days, else an estimate from the 1-year realized-vol range. Treat the estimate as rough; pass a real IV Rank for go/no-go calls near a threshold.

### `scripts/plan-lint.py`
The mechanical post-plan gates in one script. Runs `cash-check.py` and adds: DCA runway (< 3 weeks ERROR, 3–4 WARN), LEAP buys ≤ 60% of account cash, option orders allowed by each account's `constraints`, whole contracts and CC share coverage (new + open short calls ≤ 100-share lots), put/call terminology, DCA $/day ordered by conviction (from research frontmatter), a `/plan-stock` within 14 days for new deployments over $2K, an expiry on every option reference, and full account names.

```bash
.venv/bin/python3 scripts/plan-lint.py                          # latest plan
.venv/bin/python3 scripts/plan-lint.py --plan PLAN-2026-09-06.md
.venv/bin/python3 scripts/plan-lint.py --json
```

Exit 1 on any ERROR. Add `lint-ok` to a plan line to accept a deliberate exception (e.g. a user override of the conviction order). It checks against the current account and research files, so run it when the plan is written; linting an old plan compares it with today's positions.

### `scripts/account-check.py`
Validates `portfolio/accounts/*.md`, the input to every other script. Run it right after updating accounts from screenshots; plan-lint also runs it as its first check (`accounts`).

```bash
.venv/bin/python3 scripts/account-check.py         # terminal report
.venv/bin/python3 scripts/account-check.py --json
```

Checks: required frontmatter with bare-number `cash`/`total_value` (no inline comments), freshness (> 7 days WARN), clean ticker/option labels in position cells (notes like splits go in the text), no duplicate rows, **cash net of pending** (frontmatter cash equal to the screenshot cash while a pending debit exists → ERROR), and **positions + cash reconcile to total_value** within max($100, 0.1%). Exit 1 on any ERROR.

### `scripts/execution-diff.py`
Scores last week's plan against what actually changed. Compares the latest snapshot in `portfolio/snapshots/` (saved by `account-check.py --snapshot`) with the current account files, and matches each change to the plan's orders and DCA schedule.

```bash
.venv/bin/python3 scripts/execution-diff.py          # latest snapshot → current, plan in between
.venv/bin/python3 scripts/execution-diff.py --md     # markdown table for the review
.venv/bin/python3 scripts/execution-diff.py --json
```

Overlaps the older `scripts/execution-tracker.py` (plan vs current state, carry-forwards); merging the two is planned (NOTES.md TODO #12).

Verdicts: ✅ done · ⚠️ partial · ⏳ open (GTC/keep/trigger-based, not filled) · ❌ not done · ❌ still buying (a cancel/pause the position contradicts) · ❔ manual. Also lists **off-plan** changes (no order or DCA line explains them) and the execution rate. Conditionals appear only when their ticker moved. `/portfolio-review` Step 0b starts from this. Exit 2 when there's no prior snapshot yet.

### `scripts/privacy-check.py`
Blocks personal data from this public repo. Runs automatically as a git pre-commit hook on staged lines. It holds no personal terms itself: at run time it reads account IDs, cash/total values, position quantities and cost-basis prices from `portfolio/accounts/*.md`, plus extra words from the gitignored `portfolio/private-terms.txt`.

```bash
.venv/bin/python3 scripts/privacy-check.py        # staged changes (what the hook runs)
.venv/bin/python3 scripts/privacy-check.py --all  # every tracked file
```

Add `privacy-ok` to a line to allow a false positive. One-time setup per clone: `git config core.hooksPath .githooks`.

### `scripts/whale-tracker.py`
Tracks institutional activity, insider transactions, and unusual options volume. Surfaces "smart money" signals: insider buying/selling clusters, institutional holding changes, and unusual options activity.

Data sources (all free, no API keys): SEC EDGAR (Form 4 insider filings via EFTS API + company submissions), Finviz (institutional holders, insider fallback), Yahoo Finance via yfinance (options chain unusual activity).

```bash
.venv/bin/python3 scripts/whale-tracker.py AAPL                  # single ticker, 30-day lookback
.venv/bin/python3 scripts/whale-tracker.py AAPL --days 90         # custom lookback
.venv/bin/python3 scripts/whale-tracker.py AAPL TSLA NVDA         # multiple tickers
.venv/bin/python3 scripts/whale-tracker.py --portfolio            # all held positions (reads account files)
.venv/bin/python3 scripts/whale-tracker.py AAPL --json            # JSON output
.venv/bin/python3 scripts/whale-tracker.py AAPL --insider-only    # just insider data
.venv/bin/python3 scripts/whale-tracker.py AAPL --options-only    # just unusual options
```

Signals: cluster buying (3+ insiders = STRONG), large purchases (>$500K), C-suite buying, unusual options volume (V/OI >3x), put/call skew. Results cached for 1 hour. Graceful degradation if a data source fails.

### `scripts/cc-check.py`
Covered-call candidate check for **one stock** (several tickers = the same check on each, plus a comparison table). Answers four questions and prints a lifecycle **stage**:
1. **Conviction:** research conviction, thesis, freshness (≥ 7 YES · 6 OK · 5 WEAK · < 5 NO).
2. **Volatility:** live IV vs realized vol, IV Rank, best 20–50 DTE / 0.15–0.30-delta call scored with the CC Sharpe gates (premium ≥ 15%/yr RICH, 10–15 GOOD, 6–10 THIN).
3. **Simulation:** buy-write vs buy-hold since 2016 via `cc-backtest.py` (CAGR uplift, premium/yr, % of 1-year windows that beat holding, uplift in rallies vs down years, drawdown).
4. **Sizing:** conviction band × portfolio value → max shares and whole lots; shares to buy to start (2 lots allow a strike ladder).

Stages: **ACCUMULATE → HOLD, WAIT → SELL CALLS** (plus OVER BAND / CALLS ON EXISTING ONLY / NOT A CANDIDATE). Lifecycle rules: `knowledge/strategies/when-to-cc.md` → "Building a Covered-Call Position". Used by `/strategy-theta-gang cc-check` and `compare`.

```bash
.venv/bin/python3 scripts/cc-check.py GOOG                          # one stock
.venv/bin/python3 scripts/cc-check.py GOOG AMZN TSLA QQQ            # each + comparison
.venv/bin/python3 scripts/cc-check.py GOOG --portfolio-value 700000 --no-portfolio   # cloud
.venv/bin/python3 scripts/cc-check.py GOOG --start 2019-01-01 --sim-delta 0.15 --json
```

### `scripts/cc-backtest.py`
Buy-write vs buy-hold per underlying since 2016. Self-financing like Cboe's buy-write indexes (premium buys shares; option losses sell shares), marked to market daily. Pricing: Black-Scholes from 30-day realized vol × VRP, with a call-skew adjustment (`--skew`, default −0.5) and a bid/ask haircut (`--haircut`, default 5%). Testable playbook rules: `--skip-earnings` (needs `lxml`), `--skip-oversold` (close > 20-day & RSI ≥ 35), `--early-close 0.5`. Reports CAGR and drawdown for both, premium/yr, coverage, % called, % of rolling 1-year windows that beat holding, and the uplift in rallies vs down years. Model prices: compare names, settings and rules; don't forecast income. Results feed `when-to-cc.md` → Backtested Rules.

```bash
.venv/bin/python3 scripts/cc-backtest.py GOOG AMZN TSLA QQQ                 # 0.20-delta, 30-day cycles
.venv/bin/python3 scripts/cc-backtest.py GOOG --mode grid                   # delta x DTE grid for one stock
.venv/bin/python3 scripts/cc-backtest.py GOOG AMZN --mode rules             # naive vs each rule vs combined
.venv/bin/python3 scripts/cc-backtest.py TSLA --delta 0.15 --dte 21 --skip-earnings --skip-oversold
.venv/bin/python3 scripts/cc-backtest.py TSLA --mode structures             # ladder vs uniform strikes
```

### Tests
`tests/` (pytest; synthetic data and fake tickers only, since this repo is public). Covers `exposure.py` (option-label parsing, delta dollars, leveraged roll-up, reconciliation), `cc-backtest.py` (pricing, skew/haircut, indicators, each rule filter, daily equity; buy-write vs hold in flat, rally and crash paths), `cc-check.py` (fit, sizing, verdicts, lifecycle stage) and `option-scores.py` CC gates 5–6. Run: `.venv/bin/python3 -m pytest -q`. Extending coverage to the other gate scripts, a pre-commit hook and CI is NOTES.md TODO #12.

### `scripts/cc-ladder-backtest.py`
Historical backtest comparing covered-call structures on volatile names: 4× uniform strike vs strike ladder vs strike + timing ladder. Results feed the Ladder Rule in `knowledge/strategies/when-to-cc.md`. Uses yfinance + scipy.

```bash
.venv/bin/python3 scripts/cc-ladder-backtest.py
```

### `scripts/app.py`
Interactive Streamlit dashboard combining all research data into one view.

```bash
.venv/bin/python3 -m streamlit run scripts/app.py
```

Panels: Market Regime, Sector Momentum, Top Picks, RSI vs FwdPE Scatter, Conviction Scores, Earnings Calendar, Near Entry Target, Research Freshness.

## Knowledge Base

Reference docs in `knowledge/` for investment decision-making. Skills consult these for context and nuance.

- `signals/` — RSI, IV rank, MACD, MA, volume interpretation guides, breakout filter, market day types
- `frameworks/` — AI capital flow model, valuation benchmarks, crypto 4-year cycle, sector momentum, evidence ladder (source grading + red flags), **position sizing** (decision flow: conviction → target → status → action; multi-factor targets), **tax rules** (multi-account sell order, wash sales, tax-loss harvesting, lot disposal method, straddle rules for hedging short-term shares, RSUs / trading windows / 10b5-1 plans)
- `sectors/` — sector-specific metrics and cycle dynamics (semiconductors)
- `strategies/` — when to sell CSPs (**CSP Score** 6-component composite, Buffer %, graded Earnings Gate), **when to sell CCs** (CC Sharpe 4-gate check, graded Earnings Gate, **Ladder Rule** for ≥2 contracts, backtest-based timing evidence), when to buy LEAPs, **execution framework** (order types, stops, exits, position sizing)
- `reference/` — influencer tracking (X/Twitter; search every account for every ticker, since the focus column isn't a filter), ThetaGang.com leaders
