# Measurement plan: B2B lead funnel

Olist runs a marketplace. To grow, it has to recruit businesses (sellers). Marketing brings in leads through
landing pages, sales reps sign them, and a signed seller only creates value once it starts selling. This plan
says what to measure at each step, which events and fields are needed, how the data is checked, and what the
current data cannot answer yet.

## 1. Objective

Grow the number of sellers who sign **and start selling**, not just the number of leads.

## 2. Decisions this plan supports

1. Where next quarter's lead generation effort goes (which lead sources, which landing pages).
2. Which landing page designs are worth an A/B test.
3. When a monthly drop needs a closer look, and when it is ordinary noise.

## 3. Questions and measures

Full definitions are in `metrics/metrics.yml`.

| Question | Measure | Window | Population |
|---|---|---|---|
| How many leads does each source bring? | Leads | first contact date | Scored cohort (Jan to May 2018) |
| Do those leads sign? | Share of leads signed within 90 days | 90 days from first contact | Cohort leads |
| Do signed sellers start selling? | Share of signed sellers with a sale within 90 days | 90 days from signing | Signed cohort sellers whose window is covered by the order file |
| What does a source produce overall? | Active sellers per 1,000 leads | both windows | Product of the two shares above |
| How fast do deals close? | Median days to sign | 90 days | Cohort leads that signed |
| Which pages work? | Share signed within 90 days, adjusted for page size | 90 days | Pages with 30+ cohort leads |
| Is tracking complete? | Share of leads with no recorded source | first contact | Cohort leads |

Why 90 days: 87% of 2018 leads that signed did so within 90 days (median 12.9 days), and a fixed window
lets a lead from January and a lead from May be compared fairly.

## 4. Events and fields to capture

| Event | Fires when | Required fields | In this data? |
|---|---|---|---|
| `landing_page_view` | a visitor loads a lead landing page | session ID, landing page ID, UTM source, medium and campaign, referrer, timestamp | **No.** Visit-to-lead conversion per page cannot be measured. |
| `lead_form_submitted` | a business submits the contact form | lead ID, landing page ID, source (from UTM), timestamp | Yes. Source missing for 14.4% of 2018 leads. |
| `sdr_first_contact` | a sales development rep first calls or emails the lead | lead ID, rep ID, timestamp | Only for leads that later signed. |
| `deal_won` | the seller signs | lead ID, seller ID, sales rep ID, timestamp, business segment, lead type | Yes, but only from Dec 5, 2017 on. |
| `deal_lost` | a lead is closed without a deal | lead ID, reason, timestamp | **No.** "Not signed" mixes lost and still open. |
| `first_sale` | the seller's first order that is not canceled or unavailable | seller ID, order ID, timestamp, value | Yes, from the order file, which is complete through Aug 23, 2018. |
| `campaign_cost` | daily spend is recorded | date, source, campaign, cost | **No.** Cost per active seller cannot be computed. |

## 5. Data quality rules

The pipeline runs 20 checks (`src/funnel/checks.py`) before any number is reported. Error-level rules stop
the run: unique keys, parseable dates, every deal linked to a lead, known order statuses, positive prices, no
seller selling before signing, every cohort lead with a complete 90-day window. Warning-level rules are
reported and designed around:

| Check | Finding | How the metrics handle it |
|---|---|---|
| D06 | 14.5% of leads have source `unknown` or empty | Reported as one "Unknown source" group and called out as a tracking gap |
| D07 | No deal won before Dec 5, 2017, but leads start in Jun 2017 | Only leads from Jan 2018 on are scored |
| D08 | 1 deal logged 1.2 days before the lead's first contact | Counted as signed on day 0 |
| D11 | Most seller profile fields are empty (93% for `has_company`) | Not used |
| D16 | Only 380 of 842 signed sellers appear in the order file | The sold rate is a lower bound, used to compare sources |

## 6. Reporting rhythm

* **Monthly:** lead source table, control chart of the share signed within 90 days, landing page view.
  A month outside the 3-sigma limits gets a written explanation before anyone acts on it.
* **Quarterly:** decision review using active sellers per 1,000 leads (and cost per active seller once spend
  data exists).

## 7. Gaps to fix first

1. **Source capture.** Tag every link to a landing page with UTM parameters and store the referrer. 66% of
   unknown-source leads arrived through the two biggest landing pages, so some source is undercounted.
2. **Page views.** Add `landing_page_view` so each page has a visit-to-lead rate, not only a lead-to-deal rate.
3. **Lost deals.** Record `deal_lost` with a reason, so open and lost leads can be told apart.
4. **Spend.** Join daily cost by source and campaign to turn active sellers per 1,000 leads into cost per
   active seller.
5. **Profile fields.** Make the few seller fields sales actually uses required at signing.

## 8. Assumptions and limits

* Lead source is the value recorded with the lead; it is not multi-touch attribution.
* Source and page comparisons are observational. A gap can come from the audience a source brings rather than
  the source itself; only a test can separate the two.
* The lead file is a random sample of Olist's leads, so counts describe the sample, not total volume.
* Active sellers per 1,000 leads multiplies two shares measured on overlapping but not identical groups
  (sellers who signed after May 25, 2018 cannot be scored for sales yet).
