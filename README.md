# Internship Scanner

Daily GitHub Actions job that researches freshman/career-adjacent opportunities
(consulting, finance, quant, PE, VC, boutique firms) and writes them straight
into Notion - plus a career-skills tip feed. Runs independently of any local
machine or app being open; see `../internship scanner` CLAUDE.md for the
broader project context (Claude HQ tracks this project's status there).

Unlike a local scheduled task, this doesn't depend on a laptop being on, an
app being open, or a project folder keeping the same path - it's just a repo
and two secrets.

## What it does

Each run (`scripts/scan.py`):

1. For each of the 3 internship tiers (Main Internships, Prestigious
   Pipeline, Boutique Pipeline): reads the existing Notion rows, asks Claude
   (with the `web_search` tool) to research updates/new programs in that
   tier's scope, and writes the result back - new rows, status/deadline
   updates, and deterministic archiving to the "Gone" database (deadline
   passed while still "open", confirmed discontinued, or "Not a Fit").
2. For each of the 4 career-skills tip tables: asks Claude for a small
   number of new, non-redundant, concrete tips (official career-center
   sources plus creator/community perspectives where findable).
3. Writes one "Daily Master Guide" row summarizing what changed.

All state lives in Notion itself - the script queries it fresh each run, so
there's no local state file to keep in sync or lose.

## One-time setup

### 1. Create a Notion integration

1. Go to [notion.so/profile/integrations](https://www.notion.so/profile/integrations)
   while logged into the **gnfa** workspace (the one holding "AI stuff").
2. **New integration** → name it something like `Internship Scanner Bot` →
   associate it with the gnfa workspace → give it content capabilities
   (Read, Update, Insert content).
3. Copy the **Internal Integration Secret** (starts with `ntn_` or `secret_`)
   - this is your `NOTION_TOKEN`.

### 2. Share the Notion pages with the integration

The integration can only see pages explicitly shared with it (sharing cascades
to child pages/databases automatically):

1. Open the **🎯 Internship Pipeline** page in Notion → `...` menu → **Connections**
   → add `Internship Scanner Bot`.
2. Do the same for the **💬 Career Skills — Quick-Glance Guides** page.

### 3. Get an Anthropic API key

This is billed separately from your Claude subscription (pay-as-you-go,
console.anthropic.com) - the GitHub Action makes real API calls that cost
real (small) amounts of money each day.

1. Go to [console.anthropic.com](https://console.anthropic.com) → **API Keys**
   → create one.
2. Copy it (starts with `sk-ant-`) - this is your `ANTHROPIC_API_KEY`.

### 4. Add GitHub repo secrets

In this repo: **Settings → Secrets and variables → Actions → New repository secret**

- `ANTHROPIC_API_KEY`
- `NOTION_TOKEN`

### 5. Test it

**Actions tab → "Daily career pipeline scan" → Run workflow** (the
`workflow_dispatch` trigger lets you fire it manually instead of waiting for
the schedule). Check the run's logs, then check Notion.

## Schedule

Runs daily at ~8:13 AM Central (`.github/workflows/scan.yml`, cron is UTC and
doesn't auto-adjust for daylight saving, so actual local time drifts an hour
across the year). Trigger manually any time via `workflow_dispatch`.

## Model

Uses `claude-haiku-5-5` (cheapest tier) - see `scripts/config.py` to change
it. The design keeps Claude's job narrow on purpose (research + structured
JSON output only); all archiving/dedup logic is deterministic Python, not
left to the model's judgment, specifically so a cheaper/less reliable model
still works.

## Relationship to the in-app "Gatekeeper" task

A separate scheduled task inside the Claude Code app ("Gatekeeper Review")
does a lighter secondary QA pass over whatever this workflow produced -
catching duplicates, stale data, or obvious mistakes. It's fine if that one
misses days (it only runs when the app is open); this GitHub Action is the
reliable primary scanner.
