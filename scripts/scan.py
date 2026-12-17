#!/usr/bin/env python3
"""Daily internship/career-skills scan, run by GitHub Actions.

Division of labor:
- Python handles everything deterministic: reading existing Notion rows,
  deciding what's expired/duplicate/"Not a Fit" and should move to Gone,
  and writing all Notion changes.
- Claude (web_search + structured output) handles only the fuzzy part:
  researching the web and returning a clean JSON list of updates/new rows.

This keeps the model's job narrow on purpose - Haiku is cheap but not as
reliable as a bigger model at long free-form multi-step tool orchestration,
so it's only ever asked to do one research pass and hand back JSON.
"""

import json
import os
import sys
from datetime import date, datetime, timezone

import anthropic

import config
import notion_client as nc

TODAY = date.today().isoformat()


def log(msg):
    print(msg, flush=True)


def research_tier(client, tier, existing):
    existing_summary = [
        {
            "name": nc.get_prop_text(row, "Name"),
            "status": nc.get_prop_text(row, "Status"),
            "deadline": nc.get_prop_text(row, "Deadline"),
            "link": nc.get_prop_text(row, "Link"),
        }
        for row in existing
    ]

    system = (
        "You are researching career-adjacent opportunities for a college freshman. "
        f"Scope for this tier: {tier['scope']}\n\n"
        "Use the web_search tool to check official firm career pages (prefer those over "
        "third-party recruiting blogs/aggregators - verify any date/status against the firm's "
        "own site before reporting it). Today's date is " + TODAY + ".\n\n"
        "You will be given the rows already tracked. For each row currently 'Watchlist - Date "
        "TBD' or 'Opens Soon', check whether it has since opened, gotten a posted deadline, or "
        "closed, and include it in `updates` if anything changed. If you can confirm via the "
        "firm's own page that a program has been discontinued entirely (not just this cycle "
        "closed), add its exact Name to `confirmed_discontinued`. For any genuinely new, real "
        "program in scope that isn't already tracked, add it to `new_rows` - priority High only "
        "if it's open right now and eligible right now (the bar: as good as BCG Launch), Medium "
        "for solid-but-not-open-yet, Low for weak/uncertain fits. Keep why_it_matters concrete - "
        "what it is, who's eligible, what's actually due when. Never invent a program or a date - "
        "if you're not sure, leave it out rather than guess."
    )
    user = (
        "Existing tracked rows (JSON):\n" + json.dumps(existing_summary, indent=2) +
        "\n\nResearch this tier's scope and return your findings as the structured JSON schema provided."
    )

    return run_research(
        client, system, user, config.TIER_RESEARCH_SCHEMA,
        max_uses=config.TIER_WEB_SEARCH_MAX_USES,
    )


def run_research(client, system, user, schema, max_uses):
    messages = [{"role": "user", "content": user}]
    tools = [{"type": "web_search_20260318", "name": "web_search", "max_uses": max_uses}]
    resp = None
    for _ in range(5):
        resp = client.messages.create(
            model=config.MODEL,
            max_tokens=config.MAX_TOKENS,
            system=system,
            tools=tools,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            messages=messages,
        )
        if resp.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": resp.content})
            continue
        break
    if resp is None:
        raise RuntimeError("no response from model")
    text = next((b.text for b in resp.content if b.type == "text"), None)
    if not text:
        raise RuntimeError(f"no text in response, stop_reason={resp.stop_reason}")
    return json.loads(text)


def build_tier_properties(row):
    props = {
        "Name": nc.title(row["name"]),
        "Company": nc.select(row["company"]),
        "Track": nc.select(row["track"]),
        "Program Type": nc.select(row["program_type"]),
        "Freshman Eligible": nc.checkbox(row["freshman_eligible"]),
        "Status": nc.status(row["status"]),
        "Priority": nc.select(row["priority"]),
        "Link": nc.url(row["link"]),
        "Why It Matters": nc.rich_text(row["why_it_matters"]),
        "Date Found": nc.date(TODAY),
        "Last Checked": nc.date(TODAY),
    }
    if row.get("deadline"):
        props["Deadline"] = nc.date(row["deadline"])
    return props


def move_to_gone(page, tier_name, reason, last_known_status):
    name = nc.get_prop_text(page, "Name") or "(untitled)"
    nc.create_page(config.GONE_DS, {
        "Name": nc.title(name),
        "Original Tier": nc.select(tier_name),
        "Company": nc.rich_text(nc.get_prop_text(page, "Company") or ""),
        "Reason Gone": nc.rich_text(reason),
        "Last Known Status": nc.rich_text(last_known_status or ""),
        "Link": nc.url(nc.get_prop_text(page, "Link")),
        "Date Found": nc.date(nc.get_prop_text(page, "Date Found")),
        "Date Moved": nc.date(TODAY),
    })
    nc.trash_page(page["id"])


def archive_stale_rows(existing, tier_name, discontinued):
    """Pure-Python, no-API-call pass: moves deadline-passed or 'Not a Fit'
    rows to Gone. Runs every day for every tier regardless of whether that
    tier got a research pass today - it's free, so there's no reason to
    throttle it."""
    moved = 0
    for row in existing:
        name = nc.get_prop_text(row, "Name")
        status = nc.get_prop_text(row, "Status")
        if status == "Applied":
            continue
        deadline = nc.get_prop_text(row, "Deadline")
        reason = None
        if status == "Not a Fit":
            reason = "Marked 'Not a Fit' by user - cleared from active view."
        elif name in discontinued:
            reason = f"Confirmed discontinued via official site as of {TODAY}."
        elif deadline and status in config.OPEN_STATUSES and deadline < TODAY:
            reason = f"Deadline {deadline} passed while status was still '{status}' - never applied."
        if reason:
            move_to_gone(row, tier_name, reason, status)
            moved += 1
    return moved


def process_tier(client, tier, do_research):
    existing = nc.query_data_source(tier["ds_id"])
    by_name = {nc.get_prop_text(row, "Name"): row for row in existing}

    added = updated = 0
    discontinued = set()

    if do_research:
        result = research_tier(client, tier, existing)
        discontinued = set(result.get("confirmed_discontinued", []))

        for new_row in result.get("new_rows", []):
            if tier["freshman_only"] and not new_row.get("freshman_eligible"):
                continue
            if new_row["name"] in by_name:
                continue
            nc.create_page(tier["ds_id"], build_tier_properties(new_row))
            added += 1

        for upd in result.get("updates", []):
            row = by_name.get(upd["name"])
            if not row:
                continue
            current_status = nc.get_prop_text(row, "Status")
            if current_status == "Applied":
                continue
            props = {
                "Status": nc.status(upd["new_status"]),
                "Why It Matters": nc.rich_text(upd["new_why_it_matters"]),
                "Last Checked": nc.date(TODAY),
            }
            if upd.get("new_deadline"):
                props["Deadline"] = nc.date(upd["new_deadline"])
            nc.update_page(row["id"], props)
            updated += 1

    moved = archive_stale_rows(existing, tier["name"], discontinued)

    label = tier["name"] if do_research else f"{tier['name']} (archive-only, no research today)"
    log(f"  {label}: +{added} new, {updated} updated, {moved} moved to Gone")
    return added, updated, moved


def research_tips(client, table):
    existing = nc.query_data_source(table["ds_id"])
    existing_tips = [nc.get_prop_text(row, "Tip") for row in existing]

    system = (
        f"You curate a quick-glance career-skills tip table: '{table['name']}'. Use web_search "
        "to find a small number of genuinely new, concrete, practical tips in this spirit - try "
        "to surface Creator/Social or Community Forum perspectives (named creators, forum threads) "
        "alongside official career-center sources, but never invent a 'social' framing for an "
        "ordinary article - use Career Center/Official honestly when that's what a source actually "
        "is. Only return tips that are genuinely new and not a near-duplicate of an existing one. "
        "It is completely fine to return an empty list if nothing new and non-redundant turns up - "
        "do not force it."
    )
    user = (
        "Tips already in this table:\n" + json.dumps(existing_tips, indent=2) +
        "\n\nFind 0-2 new tips and return them as the structured JSON schema provided."
    )
    return run_research(
        client, system, user, config.TIP_RESEARCH_SCHEMA,
        max_uses=config.TIP_WEB_SEARCH_MAX_USES,
    )


def process_tip_table(client, table):
    result = research_tips(client, table)
    added = []
    for tip in result.get("new_tips", []):
        nc.create_page(table["ds_id"], {
            "Tip": nc.title(tip["tip"]),
            "Source Type": nc.select(tip["source_type"]),
            "Source Name": nc.rich_text(tip["source_name"]),
            "Link": nc.url(tip["link"]),
            "Date Found": nc.date(TODAY),
        })
        added.append((table["name"], tip["tip"]))
    log(f"  {table['name']}: +{len(added)} new tips")
    return added


def write_daily_guide(all_new_tips, tips_research_ran):
    existing = nc.query_data_source(config.DAILY_GUIDE_DS)
    for row in existing:
        if nc.get_prop_text(row, "Date") == TODAY:
            log("  Daily Master Guide row for today already exists - skipping")
            return

    if all_new_tips:
        table_name, tip_text = all_new_tips[0]
        featured = f"{table_name}: {tip_text}"
        additions = "; ".join(f"{t}: {tip}" for t, tip in all_new_tips)
    elif tips_research_ran:
        featured = "No new tips today - the four tip tables already cover the ground well."
        additions = "No new tips added today"
    else:
        featured = "Tip research runs weekly (Mondays) to keep costs down - nothing checked today."
        additions = "Skipped today - tip research only runs on Mondays"

    name = f"Daily Guide - {datetime.now(timezone.utc).strftime('%B %-d, %Y')}"
    nc.create_page(config.DAILY_GUIDE_DS, {
        "Name": nc.title(name),
        "Date": nc.date(TODAY),
        "Summary": nc.rich_text(
            "Automated GitHub Actions run - see the four skill tables above for the current full "
            "set of tips; this row tracks what changed today rather than re-summarizing everything."
        ),
        "Featured Tip": nc.rich_text(featured),
        "New Additions Today": nc.rich_text(additions),
    })


def main():
    if not os.environ.get("ANTHROPIC_API_KEY") or not os.environ.get("NOTION_TOKEN"):
        log("FATAL: ANTHROPIC_API_KEY and NOTION_TOKEN must be set")
        return 1

    client = anthropic.Anthropic()
    totals = {"added": 0, "updated": 0, "moved": 0}

    # Vacation-safety-net mode: this scan is a fallback for whenever the
    # user isn't around to drive things directly, not the main workflow -
    # so research is spread thin. Every tier gets a free, no-API-call
    # archive-only pass every day; only one tier per day (rotating) gets an
    # actual web_search research pass, so each tier is still re-researched
    # roughly every 3 days without paying for 3x the searches daily.
    research_idx = date.today().timetuple().tm_yday % len(config.TIERS)
    log(f"=== Internship tiers (researching: {config.TIERS[research_idx]['name']}) ===")
    for i, tier in enumerate(config.TIERS):
        try:
            added, updated, moved = process_tier(client, tier, do_research=(i == research_idx))
            totals["added"] += added
            totals["updated"] += updated
            totals["moved"] += moved
        except Exception as e:
            log(f"  ERROR processing {tier['name']}: {e}")

    tips_research_ran = datetime.now(timezone.utc).weekday() == config.TIP_RESEARCH_WEEKDAY
    all_new_tips = []
    if tips_research_ran:
        log("=== Career skills tip tables (weekly run) ===")
        for table in config.TIP_TABLES:
            try:
                all_new_tips.extend(process_tip_table(client, table))
            except Exception as e:
                log(f"  ERROR processing {table['name']}: {e}")
    else:
        log("=== Career skills tip tables: skipped (weekly, runs Mondays only) ===")

    log("=== Daily Master Guide ===")
    try:
        write_daily_guide(all_new_tips, tips_research_ran)
    except Exception as e:
        log(f"  ERROR writing daily guide: {e}")

    log(
        f"\nDone. {totals['added']} new rows, {totals['updated']} updated, "
        f"{totals['moved']} moved to Gone, {len(all_new_tips)} new tips."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
