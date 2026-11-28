# Decisions

## Built
- One definition per metric in Python/SQL, with tests. The API serves these; the UI only displays them.
- A summary database rebuilt at startup. The source is read-only.
- Service screen: Q1 by default, worst 10, order counts with low-sample warnings, region filter.
- Cold chain: API only.

Service came first: it is the first ask and its data is local.

## Not built
- Cold chain screen, plain-English questions, freight cost, returns as % of dispatch value, leakage by category and carrier, competitor price position.
- Freight and price need extra fetching and matching. Wrong matches would give misleading numbers.
- No login. The region filter is a view, not access control.

## Assumptions and conflicts
- **Cases vs eaches:** both are shown, converted using `case_pack_at_order`.
- **Q1:** April–June 2026 (April–March financial year). Relative periods count from the latest order date, 30 June 2026.
- **Service scope:** DELIVERED and PARTIAL orders, by order date. Cancelled and open orders are excluded; they have no delivery record.
- **On time:** `delay_minutes` <= 30.
- **In full:** >= 90% of eaches per order. No delivered or partial order is 100% filled, and under 1% reach 95%. The 90% line is my choice for comparison, not a business standard. OTIF depends heavily on it and needs client sign-off.
- Test outlets (`TST%`) are excluded from service and cold chain delivery and return figures. Closed and deleted outlets stay in totals but not outlet rankings.
- **Chilled delivery:** includes a chilled item with delivered quantity above zero.
- **Near expiry:** 0–7 days left in the latest weekly snapshot; expired is separate. SKUs missing from that snapshot are not counted.
- **Cold chain returns:** reason RT06 by return date; approved and pending shown separately.

## Data issues found
- No order line is fully delivered.
- `delay_minutes` often differs from timestamp gaps by whole hours; cause unknown. I use `delay_minutes`: its 120-minute split matches where failure reasons are recorded.
- `line_value_inr` is based on ordered quantity. Headers matched lines within Rs 1 for all sources, so the documented mismatch did not reproduce.
- OPEN orders have delivered quantities but no delivery record.
- 2,493 orders are dated after the outlet's closed date (not corrected).
- 1,291 of 14,000 return rows exceed the line's delivered quantity; 900 quantities are negative.
- Shared GST numbers, phones and coordinates suggest some duplicate outlets; not merged. City spellings are not normalised.
- Orders from each of the 5 regions are served by all 8 warehouses (all dates, delivered and partial orders). Confirm this mapping; the region filter follows the order's region, not the warehouse's location.

## Next, with two more weeks
Confirm the OTIF, delay and expiry rules with the client; finish the missing asks; resolve duplicate outlets; add authentication with server-enforced regions; add data quality checks to each load.

## What breaks first in production
- The full rebuild at every startup. At 100x volume (about 51 million order lines) it needs scheduled incremental loads into a server database or warehouse.
- Data goes stale while the app runs.
- A new date, unit or status format could silently distort or drop figures; there is no load validation.
- No authentication: anyone with access can see every region.