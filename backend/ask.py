"""Rule-based Ask box (no LLM). Numbers come from the metric layer.
Any word it does not understand causes a refusal, so no filter is silently ignored."""
import re
from datetime import timedelta

import coldchain
import metrics

PERIODS = [(r"last complete quarter|last quarter", "last_quarter"),
           (r"last month", "last_month"), (r"previous week|prior week", "prior_week"),
           (r"last week|last 7 days", "last_week"), (r"q1", "q1")]
MEASURES = [
    (r"on time in full|otif", "otif_pct"),
    (r"on time(?: rate| delivery)?", "on_time_pct"),
    (r"(?:more than|over) (?:two|2) hours? late|over 2h late", "late_2h_pct"),
    (r"(?:each|eaches|unit) fill(?: rate)?|fill rate in (?:eaches|units)", "each_fill_pct"),
    (r"case fill(?: rate)?|fill rate in cases", "case_fill_pct"),
    (r"fill rate", "fill"),
    (r"temperature excursions?|excursions?(?: rate)?", "excursion"),
    (r"cold chain returns?", "cold_returns"),
    (r"near expiry(?: chilled)?(?: stock)?", "near_expiry"),
]
GROUPS = [(r"outlets?|shops?", "outlet"), (r"routes?", "route"),
          (r"warehouses?|dcs?", "warehouse"), (r"regions?", "region"),
          (r"monthly|month", "month")]
NUMBERS = {"three": 3, "five": 5, "ten": 10}
FILLER = set("which what was were is are the a an of for in on by had has have did "
             "do does show me give list with and our".split())
LABELS = {"case_fill_pct": "Fill rate (cases)", "each_fill_pct": "Fill rate (eaches)",
          "otif_pct": "OTIF", "on_time_pct": "On time", "late_2h_pct": "Over 2h late"}
EXAMPLES = [
    "Why did fill rate drop in the West last week?",
    "Which five outlets had the lowest case fill rate last month?",
    "What was OTIF by region for the last complete quarter?",
    "Which routes are more than two hours late on more than one delivery in ten?",
    "Temperature excursions per hundred chilled deliveries, by month",
]


def take(text, pattern):
    """Find a phrase and remove it from the text."""
    regex = re.compile(rf"\b(?:{pattern})\b")
    match = regex.search(text)
    return match, regex.sub(" ", text) if match else text


def pick(text, table):
    found = []
    for pattern, value in table:
        match, text = take(text, pattern)
        if match:
            found.append((value, match.group()))
    return found, text


def refuse(reason):
    return {"ok": False, "answer": f"I can't answer that reliably. {reason}",
            "tables": [], "notes": [], "examples": EXAMPLES}


def reply(text, tables, notes):
    return {"ok": True, "answer": text, "tables": tables, "notes": notes, "examples": []}


def table(title, columns, rows):
    return {"title": title, "columns": columns, "rows": rows}


def answer(db, question, region_id=None):
    text = " ".join(re.sub(r"[^a-z0-9]+", " ",
                           question.lower().replace("%", " percent ")).split())
    grouped_by = bool(re.search(r"\bby (?:outlet|shop|route|warehouse|dc|region)", text))
    regions = {r["region_name"].lower(): r["region_id"]
               for r in db.execute("SELECT * FROM regions")}

    _, text = take(text, r"excluding (?:closed and test|test and closed) (?:outlets|shops)")
    periods, text = pick(text, PERIODS)
    named, text = pick(text, [(rf"(?:the )?{n}(?: region)?", n) for n in regions])
    limit, text = take(
        text, r"(?:\d{1,2}|three|five|ten)(?= (?:worst |lowest )?"
              r"(?:outlets|shops|routes|warehouses|regions))|(?<=worst )\d{1,2}")
    threshold, text = take(
        text, r"more than (?:(?:one|1) (?:delivery |deliveries )?in (?:ten|10)"
              r"(?: deliveries)?|(\d{1,2}) percent(?: of deliveries)?)")
    _, text = take(text, r"per (?:hundred|100)(?: chilled)?(?: deliveries)?")
    measures, text = pick(text, MEASURES)
    lowest, text = take(text, r"lowest")
    highest, text = take(text, r"highest|most")
    worst, text = take(text, r"worst|bottom")
    groups, text = pick(text, GROUPS)
    why, text = take(text, r"why")
    if why:
        _, text = take(text, r"drop|dropped|fall|fell|decline|declined|change|changed")
    if any(m[0] == "near_expiry" for m in measures):
        _, text = take(text, r"current|currently|now")

    unknown = [word for word in text.split() if word not in FILLER]
    if unknown:
        return refuse(f"I didn't understand: {', '.join(unknown)}.")
    if len(measures) != 1:
        return refuse("Ask about exactly one measure.")
    if max(len(periods), len(named), len(groups)) > 1:
        return refuse("Use at most one period, one region and one grouping.")

    measure = measures[0][0]
    period = periods[0][0] if periods else None
    group, group_word = groups[0] if groups else (None, "")
    high_is_bad = measure in ("late_2h_pct", "excursion")
    if (highest and not high_is_bad) or (lowest and high_is_bad):
        return refuse("I only rank from worst to best.")
    if (lowest or highest or worst) and group in (None, "month"):
        return refuse("Rankings need outlets, routes, warehouses or regions.")

    notes = []
    if named:
        region_id = regions[named[0][0]]
    elif group == "region":
        region_id = None
    elif region_id is not None:
        notes.append("The region selected on screen is applied.")
    region_name = next((n.title() for n, i in regions.items() if i == region_id),
                       "All regions")
    count = None
    if limit:
        count = NUMBERS.get(limit.group()) or int(limit.group())
        if count < 1 or group is None:
            return refuse("A result limit needs a grouping and must be above zero.")

    if threshold and (measure != "late_2h_pct" or group in (None, "month") or why):
        return refuse("Thresholds work only for 'more than two hours late'.")

    ranges = metrics.periods(metrics.anchor_date(db))
    if why:
        if measure not in ("fill", "case_fill_pct", "each_fill_pct") or group \
                or period in ("q1", "prior_week"):
            return refuse("'Why' works for fill rate over last week, month or quarter.")
        return explain_fill(db, ranges, period or "last_week", region_id,
                            region_name, measure, notes)

    if measure in ("excursion", "cold_returns", "near_expiry"):
        return cold_answer(db, ranges, measure, period, group, group_word,
                           count, region_id, region_name, notes,grouped_by)

    if group == "month":
        return refuse("Service measures by month are not supported.")
    if not period:
        period = "q1"
        notes.append("No period given, so Q1 is used.")
    start, end = ranges[period]
    sort = "case_fill_pct" if measure == "fill" else measure
    rows = metrics.service(db, start, end, group=group or "total",
                           region_id=region_id, sort=sort)
    if not rows:
        return reply("No delivered orders for this selection.", [], notes)
    scope = f"{region_name}, {start} to {end}"

    if threshold:
        cutoff = int(threshold.group(1) or 10)
        matched = [r for r in rows if r["late_2h_pct"] > cutoff]
        headline = (f"{len(matched)} of {len(rows)} {group}s were more than 2 hours late "
                    f"on over {cutoff}% of delivered orders ({scope}).")
        rows = matched
    elif group:
        if count is None and not grouped_by:
            count = 5 if group_word.endswith("s") else 1
        rows = rows[:count]
        headline = (f"{LABELS[sort]} by {group}, worst first ({scope}). Worst: "
                    f"{rows[0]['name']} at {rows[0][sort]}% from {rows[0]['orders']} orders.")
    else:
        keys = ["case_fill_pct", "each_fill_pct"] if measure == "fill" else [sort]
        values = ", ".join(f"{LABELS[k]} {rows[0][k]}%" for k in keys)
        headline = f"{values} from {rows[0]['orders']} orders ({scope})."
    if group == "outlet":
        notes.append("Outlet lists include only active outlets. Check order counts.")
    notes.append("In full means at least 90% of eaches (our assumption).")
    return reply(headline, [table("Result", ["Name", "Orders", *LABELS.values()],
                 [[r["name"], r["orders"], *[r[k] for k in LABELS]] for r in rows])], notes)


def explain_fill(db, ranges, period, region_id, region_name, measure, notes):
    start, end = ranges[period]
    prev_end = start - timedelta(days=1)
    if period == "last_week":
        prev_start = ranges["prior_week"][0]
    else:
        months = 1 if period == "last_month" else 3
        index = start.year * 12 + start.month - 1 - months
        prev_start = start.replace(year=index // 12, month=index % 12 + 1)

    def service(a, b, group="total"):
        return metrics.service(db, a, b, group=group, region_id=region_id)

    now, before = service(start, end), service(prev_start, prev_end)
    if not now or not before:
        return reply("Not enough delivered orders to compare the two periods.", [], notes)
    now, before = now[0], before[0]
    key = "each_fill_pct" if measure == "each_fill_pct" else "case_fill_pct"
    change = round(now[key] - before[key], 2)
    verdict = "dropped" if change < 0 else "did not drop"
    headline = (f"{region_name}: {LABELS[key].lower()} {verdict}: {before[key]}% to "
                f"{now[key]}% ({change:+.2f} points), {prev_start}–{prev_end} "
                f"vs {start}–{end}.")
    if abs(change) < 1:  # assumption: under 1 point is a small change
        headline += " This is a small change (under 1 point)."

    params = {"s": str(start), "e": str(end), "ps": str(prev_start),
              "pe": str(prev_end), "region": region_id}
    ordered = db.execute("""
        SELECT TOTAL(CASE WHEN order_date >= :s THEN ordered_eaches END),
               TOTAL(CASE WHEN order_date <= :pe THEN ordered_eaches END)
        FROM fact_order WHERE order_date BETWEEN :ps AND :e
          AND (:region IS NULL OR region_id = :region)""", params).fetchone()
    reasons = []
    for row in db.execute("""
        SELECT COALESCE(s.reason, 'Not recorded'),
          TOTAL(CASE WHEN f.order_date >= :s THEN s.short_eaches END),
          TOTAL(CASE WHEN f.order_date <= :pe THEN s.short_eaches END)
        FROM short_fact s JOIN fact_order f USING(order_id)
        WHERE f.order_date BETWEEN :ps AND :e
          AND (:region IS NULL OR f.region_id = :region)
        GROUP BY 1""", params):
        new, old = 100 * row[1] / ordered[0], 100 * row[2] / ordered[1]
        reasons.append([row[0], round(old, 2), round(new, 2), round(new - old, 2)])
    reasons.sort(key=lambda r: r[3], reverse=True)
    if change < 0 and reasons and reasons[0][3] > 0:
        headline += (f" Largest rise in shortage by recorded reason: {reasons[0][0]} "
                     f"(+{reasons[0][3]} eaches short per 100 ordered).")

    old_by_id = {r["id"]: r for r in service(prev_start, prev_end, "warehouse")}
    warehouses = [[r["name"], old_by_id[r["id"]][key], r[key],
                   round(r[key] - old_by_id[r["id"]][key], 2), r["orders"]]
                  for r in service(start, end, "warehouse") if r["id"] in old_by_id]
    warehouses.sort(key=lambda r: r[3])

    notes += [f"Orders compared: {before['orders']} before, {now['orders']} after.",
              "Reason figures are in eaches, so they explain the eaches change, not cases.",
              "These show what changed and the recorded reasons, not a proven cause."]
    return reply(headline, [
        table("Eaches short per 100 ordered, by reason",
              ["Reason", "Before", "After", "Change"], reasons),
        table(f"{LABELS[key]} by warehouse",
              ["Warehouse", "Before %", "After %", "Change", "Orders after"], warehouses),
    ], notes)


def cold_answer(db, ranges, measure, period, group, group_word,
                count, region_id, region_name, notes,grouped_by):
    allowed = (None, "month", "warehouse") if measure == "excursion" else (None,)
    if group not in allowed:
        return refuse("That grouping isn't supported for this measure.")
    if (group == "month" or measure == "near_expiry") and period:
        return refuse("Don't give a period: this uses full history or the latest snapshot.")
    if count and group != "warehouse":
        return refuse("A limit isn't supported here.")
    if not period:
        period = "q1"
        if group != "month" and measure != "near_expiry":
            notes.append("No period given, so Q1 is used.")
    start, end = ranges[period]
    data = coldchain.report(db, start, end, region_id)
    scope = f"{region_name}, {start} to {end}"

    if measure == "cold_returns":
        r = data["returns"]
        notes.append("Confirm the data: many RT06 rows are on non-chilled products.")
        return reply(f"Cold chain returns ({scope}): approved INR {r['approved_inr']:,.2f}, "
                     f"of which INR {r['approved_non_chilled_inr']:,.2f} is on non-chilled "
                     f"products; pending INR {r['pending_inr']:,.2f}.", [], notes)
    if measure == "near_expiry":
        s = data["stock"]
        rows = [[b["warehouse_name"], b["product_name"], b["batch_id"], b["days_left"],
                 b["on_hand_cases"]] for b in s["batches"]]
        return reply(f"{region_name}: {s['near_expiry_cases']:,.0f} chilled cases had 0–7 "
                     f"days left at the {s['snapshot_date']} snapshot.",
                     [table("Soonest batches (up to 10)",
                      ["Warehouse", "Product", "Batch", "Days left", "Cases"], rows)], notes)

    notes.append("The flag also appears on non-chilled deliveries; confirm what it measures.")
    if group:
        key, label = (("month", "Month") if group == "month"
                      else ("warehouse_name", "Warehouse"))
        items = data["monthly" if group == "month" else "warehouses"]
        if group == "warehouse":
            if count is None and group_word == "warehouse" and not grouped_by:
                count = 1
            items = items[:count]
        rows = [[i[key], i["chilled_deliveries"], i["excursions"], i["per_100"]]
                for i in items]
        headline = (f"Excursions per 100 chilled deliveries by month, all history, "
                    f"{region_name}." if group == "month" else
                    f"Excursions per 100 chilled deliveries by warehouse, "
                    f"highest rate first ({scope}).")
        return reply(headline, [table("Result",
                     [label, "Chilled deliveries", "Excursions", "Per 100"], rows)], notes)
    e = data["excursions"]
    if not e["chilled_deliveries"]:
        return reply("No chilled deliveries for this selection.", [], notes)
    return reply(f"{e['per_100']} excursions per 100 chilled deliveries "
                 f"({e['excursions']} of {e['chilled_deliveries']}; {scope}).", [], notes)