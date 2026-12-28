# DeductProof

**A deduction dispute desk for restaurants selling on delivery platforms.**

DoorDash, Uber Eats and Grubhub do not just take commission. Every week the payout file carries error charges, refunds, adjustments and the occasional unexplained shortfall. Somebody has to check each one and contest it, or the money is gone. DeductProof reconciles the payout export order by order, separates the expected deductions from the contestable ones, catches the households that claim the same thing every week, and writes the dispute packet — with the arithmetic, the claimant history and the evidence checklist the platform's appeal form now demands.

![Overview](docs/screenshots/overview.png)

## The evidence this is built on

**The pain is documented, specific and recurring.** Not "restaurants struggle with delivery" — the same workflow, complained about by name, across six years:

- r/smallbusiness, 376 points, 72 comments: a restaurant owner documenting that customers get instant full refunds charged back to the store with no proof, that the same names get contested repeatedly, and that fraud went from "once every other week" to "2-5 times per day". https://www.reddit.com/r/smallbusiness/comments/jfzkep/psa_restaurants_relying_on_thirdparty_delivery/
- r/restaurantowners, March 2026, 48 comments: DoorDash has moved to auto-denying merchant disputes and now forces an evidence upload (video, photos) on appeal; the operator disputes "3-5 times a week" and calls the new workflow a trap for merchants. https://www.reddit.com/r/restaurantowners/comments/1rmb96g/doordash_disputes_are_now_requiring_evidence_get/
- Same complaint pattern recurs in 2024, 2025 and 2026 threads: delivery error charges, repeat scam customers, complaints filed with state DOJs. This is a standing operational job, not a bad month.

**Money is already being spent on the adjacent workflow.** Operators pay per location per month for restaurant back-office software, which is the budget this would sit in: Ottimate (formerly Plate IQ) is estimated at roughly $100–$500 per location per month by third-party analysis, and Restaurant365 sells modular per-location pricing. https://invoiceextraction.com/blog/ottimate-pricing

**The labour is real and recurring.** The 2026 thread describes a manager reviewing adjustments daily and disputing 3–5 times a week — Sunday-night work that no POS report does for them.

## What it does

1. **Import** the platform's payout export (CSV). Columns are mapped from the platform's own headers (`Order ID`, `Net Payout`, `Error Charges`, …) with an alias table, so no API access is required.
2. **Reconcile** every order: subtotal minus commission, marketing, fees, refunds and adjustments must equal the reported payout. Any gap is a `variance` deduction with the exact arithmetic attached.
3. **Classify** each deduction as expected (commission, marketing, fees) or contestable (error charge, refund, adjustment, unexplained variance), with a severity band by amount.
4. **Cluster claimants** by name and address: a household with three or more contestable claims becomes a repeat-claimant record with its value, span and order list.
5. **Draft the dispute packet**: order arithmetic, claimant history, the evidence checklist the appeal flow requires (handoff photo, driver pickup, timestamps), a ready-to-send claim paragraph, and the contest deadline computed from the store's window.
6. **Track outcomes** — filed, won, lost, withdrawn — with recovered amounts and win/loss counts.

![Repeat claimants](docs/screenshots/claimants.png)

## Run it

```bash
pip install -r requirements.txt
python3 -m deductproof seed      # 3 stores, ~1,240 orders, 70 days of payout history
python3 -m deductproof serve     # http://127.0.0.1:8000
```

Import a real export:

```bash
python3 -m deductproof import payout.csv --store "Fell Street Kitchen" --platform "DoorDash"
python3 -m deductproof report
```

Tests: `python3 -m pytest -q` (7 tests: header mapping, order arithmetic, variance, classification, claimant clustering, packet contents, dispute lifecycle).

## What actually works

- The reconciliation is real arithmetic, not a heuristic: expected payout vs reported payout, per order, with the difference surfaced.
- Repeat-claimant detection works on the shipped data: the seeded ring (nine weekly claims from one household) is caught and named in every packet.
- Dispute packets are generated from the data — order facts, arithmetic, claimant history, checklist, deadline — and the lifecycle (draft → filed → won/lost, with recovery) is persisted and counted.
- CSV import handles platform-style headers, including `$`, commas and parenthesised negatives.
- The whole thing runs offline on SQLite with no third-party services.

## What does not work, and the two risks

- **The demo data is synthetic.** The exports are shaped like merchant payout files (column names, deduction categories) but they are generated, not pulled from a real merchant account. The first real task is validating the alias table and the deduction taxonomy against actual DoorDash and Uber Eats exports from a handful of stores.
- **Risk 1 — the platforms can close the door.** If DoorDash or Uber Eats stop allowing merchant-initiated disputes, or gate the appeal flow behind their own UI only, the filing half of this product loses value. The reconciliation and repeat-claimant detection survive that; the "we file it for you" pitch does not. Nothing here pretends to have API access today.
- **Risk 2 — the price has to beat a manager on Sunday night.** At $99–$199 per location per month, this has to recover several times its fee to be an easy yes, and the honest answer is that recovery rates depend on the platform's mood. The product's defensible part is the evidence trail, not a guaranteed win rate.
- **Not built:** automatic filing into the platform portals, OCR of receipts and photos, POS integration, per-market tax/fee rules, multi-user roles, and any accounting-system export.

## Market, payer, price

- **Who pays:** the operator — a multi-unit restaurant group first (5–50 locations), where one AP or ops manager already does this work, then single-unit owners through a cheaper tier.
- **What they spend today:** per-location back-office software at roughly $100–$500/month per location (Ottimate, Restaurant365), plus the labour of daily adjustment review.
- **Price:** $99–$199 per location per month for reconciliation plus dispute drafting; a recovery-share tier (15–20% of recovered deductions) for single-unit stores, which is how parcel-audit vendors already price this kind of work.
- **Market:** the delivery-platform side of restaurant revenue is large and growing, and the deduction problem scales with it. I am not quoting a market-size figure here that I could not verify for this specific niche; the closest verified anchor is the restaurant back-office software spend above.

## Why now

Two things changed. Platforms tightened dispute handling: DoorDash now auto-denies first-pass disputes and requires an evidence upload on appeal (documented March 2026), which turns a five-minute complaint into a documentation job most stores cannot do. And photo/video evidence is now cheap to capture and store, so an evidence-first packet is practical where it was not five years ago.

## The hardest part

Not the arithmetic — that is trivial. It is deciding what counts as contestable and assembling evidence that survives a platform's review, per platform, per market, without generating so many junk disputes that the account gets throttled. That is a data problem (which deduction codes actually get reversed, for which stores, at what evidence level), and it only exists once real merchants are on board.

## What I would build next

1. Validate the alias table and taxonomy against real exports from 3–5 stores; publish a per-platform reversal-rate table so the product can say what a dispute is worth before filing.
2. A camera-first evidence capture flow: the expo station takes a handoff photo per order, so the packet has evidence for every disputed order instead of a checklist of things nobody collected.
3. Filing automation where a portal allows it, with a human confirm step.
4. Weekly recovery report by store, deduction code and claimant, exported to the operator's accountant.
5. Shared claimant intelligence across stores in a group — the same household hitting three locations is the strongest evidence there is.

## Layout

```
deductproof/
  ingest.py      CSV import, header mapping, order reconciliation, demo data
  claimants.py   repeat-claimant clustering
  disputes.py    packet generation, deadlines, lifecycle
  api.py         FastAPI app and routes
  web/           single-page UI (no build step)
tests/           7 tests over mapping, arithmetic, clustering, packets, lifecycle
```

## Licence

MIT. Demo data is synthetic; no merchant or platform data is included.
