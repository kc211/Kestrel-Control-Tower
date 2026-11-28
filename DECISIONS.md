# Decisions

My priority was a small system with clear, explainable numbers. I started with service (the first ask), then cold chain, then a question box that builds on both.

## What I built
- **Service:** fill rate, OTIF and lateness, with the worst 10, a region filter and low-sample warnings. Q1 is shown by default.
- **Cold chain:** excursions, near-expiry stock and cold chain returns.
- **Ask:** rule-based, not an LLM. It needs no API key and gives repeatable answers, but understands limited wording. It refuses words it does not recognise. "Why" shows what changed by shortage reason and warehouse; it does not prove a cause.
- Calculations stay in the backend. A summary database is rebuilt at startup, and the source database is only read.

## What I did not build
- **Freight cost, returns as % of dispatch value, leakage by category and carrier.**
- **Competitor prices.** These and freight need extra data collection and matching, and wrong matches would mislead.
- **Login.** The region filter is a view, not access control.

## Assumptions
- **Cases or eaches?** The two stakeholders disagree, so I show both. In-full uses eaches.
- **Q1** is April–June 2026. "Last" periods count back from 30 June 2026.
- **Service** includes delivered and partial orders only, by order date.
- **On time:** delay of 30 minutes or less.
- **In full:** at least 90% of eaches in an order. No order is 100% filled and under 1% reach 95%. **This is my threshold, not a business standard. OTIF depends on it and needs client approval.**
- **Outlets:** test outlets are excluded from service, cold chain delivery and return figures. Closed and deleted outlets count in totals but not outlet rankings.
- **Cold chain:** near expiry means 0–7 days left in the latest weekly stock snapshot. Returns use reason code RT06, with approved and pending shown separately.
- **Small change:** a fill rate change under 1 point.

## Data issues to confirm with the client
- 76% of cold chain return rows (592 of 783) are for non-chilled products. I keep them and show the approved non-chilled value.
- Excursion rates are similar for chilled (3.12%) and non-chilled (2.95%) deliveries.
- Delay minutes often differ from arrival timestamps by whole hours. I use delay minutes because its 120-minute split matches where failure reasons are recorded.
- Orders from every region are served by all 8 warehouses.
- Open orders have delivered quantities but no delivery record.
- Header totals matched line totals (based on ordered quantity) within Rs 1; the documented mismatch did not appear.
- Not corrected: 2,493 orders dated after outlet closure; 1,291 of 14,000 return rows exceed delivered quantity; 900 return quantities are negative; likely duplicate outlets; inconsistent city spellings.

## With two more weeks
Confirm the business rules, add freight and price comparison, resolve duplicate outlets, add data checks on loading, and add login with region-based access.

## What breaks first in production
- **Startup rebuild:** at 100x volume (about 51 million order lines), I would move to scheduled incremental loads in a server database or warehouse.
- **Freshness:** data does not update while the app is running.
- **Data changes:** new date, unit or status formats could silently distort results.
- **Fixed warning:** the counts in the cold chain screen's warning do not update.
- **Security:** anyone with access can see all regions.