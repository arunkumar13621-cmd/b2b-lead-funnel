# B2B Lead Funnel Measurement

Which lead sources and landing pages bring business customers who **sign and then start selling**?

This project measures a real B2B funnel from Olist, a Brazilian marketplace that recruits other businesses as
sellers. Marketing brings leads in through landing pages, sales reps sign them, and a signed seller only adds
value once it makes sales. The project follows every lead through those steps, checks the data before trusting
it, and turns the result into a measurement plan, a metric dictionary, reusable SQL models, a dashboard and a
recommendation with its limits stated.

## Data

Real, anonymized data that Olist published on Kaggle (CC BY-NC-SA 4.0, see `DATA_NOTICE.md`):

| File | Rows | What it holds |
|---|---:|---|
| `olist_marketing_qualified_leads_dataset.csv` | 8,000 | Leads (Jun 2017 to May 2018): first contact date, landing page, source |
| `olist_closed_deals_dataset.csv` | 842 | Signed deals: seller, reps, signing time, segment |
| `olist_orders_dataset.csv` | 99,441 | Marketplace orders and their status |
| `olist_order_items_dataset.csv` | 112,650 | Items per order, with seller and price |
| `olist_sellers_dataset.csv` | 3,095 | Sellers |

Each file was downloaded from two independent GitHub mirrors and the SHA-256 checksums matched
(`data/MANIFEST.json`). `scripts/fetch_data.sh` downloads them again and checks them.

## What the data checks found first

20 checks run before any number is reported (13 pass, 5 warnings handled, 2 notes). The most important one:
**the deals file has no win before Dec 5, 2017**, although leads start in June 2017. A quick look at all leads
shows five months in 2017 where nobody signed, which is a gap in the file, not a sales failure. So only leads
from Jan 1 to May 31, 2018 (5,998 leads) are scored, and every one of them has a full 90-day window.

## Results (2018 leads)

| Measure | Value |
|---|---|
| Leads signed within 90 days | 11.3% (678 of 5,998; 95% interval 10.5% to 12.1%) |
| Signed sellers with a sale within 90 days | 43.6% (267 of 612) |
| Active sellers per 1,000 leads | 49 (95% interval 44 to 55) |
| Median days to sign | 10.6 days (leads that signed within 90 days) |

| Lead source | Share of leads | Signed within 90 days | Sold within 90 days of signing | Active sellers per 1,000 leads |
|---|---:|---:|---:|---:|
| Organic search | 28.9% | 12.3% | 40.4% | 50 |
| Paid search | 19.7% | 12.4% | 54.7% | 68 |
| Social | 17.5% | 5.2% | 45.8% | 24 |
| Unknown source | 14.4% | 19.6% | 39.1% | 77 |
| Direct traffic | 6.3% | 12.9% | 45.7% | 59 |
| Email | 5.8% | 3.5% | 45.5% | 16 |
| Referral | 3.5% | 10.0% | 44.4% | 44 |
| Display and other | 3.8% | 5.2% | 16.7% | 9 |

1. **Social, email and display bring 27% of leads but 12% of signed sellers.** They sign at 3.5% to 5.2%
   against 12.3% for organic search (Holm-adjusted p under 0.01 for each).
2. **Organic and paid search sign at the same rate** (12.3% and 12.4%). Paid search sellers made a first sale
   more often (55% against 40%), which would mean 68 instead of 50 active sellers per 1,000 leads, but the gap is
   not firm once seven comparisons are adjusted for (p = 0.012 alone, 0.084 adjusted).
3. **The landing page matters.** The two biggest pages sign about 20% of their leads. Holding the lead source
   fixed, they had 2.2 times the odds of signing (Mantel-Haenszel, p under 0.001); for organic search leads it is
   21.7% against 8.3%. Of 28 pages with 30+ leads, 3 are clearly above average and 11 clearly below after
   adjusting for page size.
4. **Unknown source is a tracking gap, not a channel.** It looks like the best source (19.6%), but 66% of those
   leads came in through the two strongest pages. 14.4% of 2018 leads have no recorded source.
5. **May 2018 fell below the control limit.** The share signed within 90 days dropped to 8.4% against a
   Jan to Apr baseline of 12.1% (lower limit 9.4%). Source mix explains only 0.5 of the 3.8 points; the drop
   happened inside almost every source, so the next place to look is sales follow-up or changes inside
   campaigns, not the lead mix.

### Recommendation

* Move effort from social, email and display toward search, and look at what those sources target before
  spending more there.
* Test the strongest page design on organic search traffic before rebuilding pages. Detecting a 4-point lift
  (8.3% to 12.3%) needs 904 leads per version, about 7.4 months at this sample's organic search volume on
  other pages; a 5-point lift needs 603 per version.
* Fix source tagging and add page view, lost deal and cost data (see `docs/measurement_plan.md`), then report
  cost per active seller instead of leads.
* Treat the paid search sales gap as a hypothesis; check it again with the next quarter of data.

### Limits

No cost data, so no cost per seller yet. The order file only holds 380 of the 842 signed sellers, so the sold
rate is a lower bound used to compare sources. Source and page gaps are observational. The lead file is a random
sample of Olist's leads.

## Run it

```bash
pip install -r requirements.txt
python3 -I run.py          # about 2 seconds; writes results/
python3 -I -m pytest       # 50 tests
```

Outputs in `results/`: `dashboard.html` (open in a browser), `summary.json`, CSV tables for every chart,
`data_checks.csv`, and the charts as SVG files.

## Project layout

```
sql/                 DuckDB models: staging -> lead outcomes -> seller activation -> reporting tables
src/funnel/          config, model runner, data checks, statistics, analysis, charts, dashboard
metrics/metrics.yml  metric dictionary (definition, population, window, how to read, what to watch)
docs/                measurement plan: objectives, events and fields, quality rules, gaps to fix
tests/               50 pytest tests: statistics, SQL model rules on a hand-made fixture, checks, results
```

## Methods

* 95% Wilson intervals for shares; parametric bootstrap (4,000 draws) for active sellers per 1,000 leads.
* Two-proportion z tests against organic search with Holm adjustment.
* p-chart with a Jan to Apr 2018 baseline and 3-sigma limits; mix decomposition for the month outside them.
* Beta-binomial model (maximum likelihood across all 407 cohort pages) to adjust small landing pages.
* Mantel-Haenszel common odds ratio across lead sources for the biggest-pages comparison.
* Two-sided sample size for a two-version test at 5% significance and 80% power.
