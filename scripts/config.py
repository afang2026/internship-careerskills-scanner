"""Data source IDs and per-tier/table scope definitions.

None of these IDs are secret - they're just Notion resource identifiers.
The actual credentials (ANTHROPIC_API_KEY, NOTION_TOKEN) come from env vars
set by the GitHub Actions workflow from repo secrets.
"""

MODEL = "claude-haiku-5-5"

# Cost controls - this whole scan is a vacation-safety-net fallback, not
# the primary workflow (most days the user drives this directly via
# Claude), so it's tuned for ~$0.25/month, not thoroughness. The model's
# own token cost is tiny on Haiku; the bigger unknown is the web_search
# tool's per-search cost, so search-count caps matter more than anything
# else here. See scan.py's main() for the tier-rotation logic that works
# alongside these.
MAX_TOKENS = 2048
TIER_WEB_SEARCH_MAX_USES = 2
TIP_WEB_SEARCH_MAX_USES = 1
# Career-skills tip research is evergreen advice, not time-sensitive like
# internship deadlines - only run it once a week (0 = Monday) instead of
# every scan to cut call volume roughly 7x on that part of the job.
TIP_RESEARCH_WEEKDAY = 0

# Status values that mean "still waiting / not yet actioned" - these are the
# ones eligible for auto-archiving to Gone once their deadline has passed.
OPEN_STATUSES = {"Open Now", "Opens Soon", "Watchlist - Date TBD"}

GONE_DS = "4260a08a-dfd9-81d7-8bbf-000bb8df107d"

TIERS = [
    {
        "key": "tier1",
        "name": "Main Internships",
        "ds_id": "4260a08a-dfd9-8107-9e6a-000b9883d187",
        "scope": (
            "Consulting/finance early-talent programs at BCG, McKinsey, Bain, Goldman Sachs, "
            "JPMorgan Chase, Morgan Stanley, Citi, Deloitte, EY, PwC, Accenture, and similar firms. "
            "ONLY include programs explicitly open to first-year (freshman) undergrads - do not "
            "include sophomore-only or junior-only programs here."
        ),
        "freshman_only": True,
    },
    {
        "key": "tier2",
        "name": "Prestigious Pipeline",
        "ds_id": "4260a08a-dfd9-817f-ac92-000b975d43ca",
        "scope": (
            "Quant trading (Jane Street, Citadel Securities, Hudson River Trading, Optiver, SIG, "
            "Jump Trading, DRW, Two Sigma, DE Shaw), private equity (KKR, Blackstone, Apollo, "
            "Carlyle, TPG, Bain Capital, General Atlantic), venture capital (a16z, Sequoia, Thrive "
            "Capital, Kleiner Perkins, Alumni Ventures, Insight Partners), and elite-boutique "
            "investment banking (Evercore, Centerview, Lazard, PJT Partners, Moelis, Perella "
            "Weinberg, Guggenheim). Freshman-eligible programs OR sophomore-only programs that are "
            "a realistic near-term target for a current freshman (most PE/elite-boutique recruiting "
            "is sophomore-year by design, ~12-15 months out) - set freshman_eligible honestly either "
            "way. US-based programs only, skip UK/EU-only spring weeks."
        ),
        "freshman_only": False,
    },
    {
        "key": "tier3",
        "name": "Boutique Pipeline",
        "ds_id": "4260a08a-dfd9-813d-8ac8-000b24c32ec6",
        "scope": (
            "Smaller/boutique quant shops, regional/middle-market M&A boutiques, smaller PE funds, "
            "and seed/early-stage VC funds - anything career-adjacent that doesn't fit the big-name "
            "firms in the other tiers. These rarely run structured recruiting, so most findings will "
            "be 'approach strategy' notes rather than named programs with deadlines - only propose a "
            "named program row for a genuinely specific, real, dated posting."
        ),
        "freshman_only": False,
    },
]

TIP_TABLES = [
    {
        "key": "coffee",
        "name": "Coffee Chats & Informational Interviews",
        "ds_id": "4260a08a-dfd9-8159-b8cd-000b638793d3",
    },
    {
        "key": "pitch",
        "name": "Elevator Pitch / Self-Intro",
        "ds_id": "4260a08a-dfd9-81cf-9ea6-000b2cf46fcb",
    },
    {
        "key": "linkedin",
        "name": "LinkedIn Cold Outreach",
        "ds_id": "4260a08a-dfd9-81a7-8a79-000bd86aab62",
    },
    {
        "key": "followup",
        "name": "Follow-Up Emails",
        "ds_id": "4260a08a-dfd9-81e2-8c85-000b6ad424e9",
    },
]

DAILY_GUIDE_DS = "4260a08a-dfd9-81a6-a9ae-000b75557f56"

TIER_ROW_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "company": {"type": "string"},
        "track": {"type": "string"},
        "program_type": {"type": "string"},
        "freshman_eligible": {"type": "boolean"},
        "status": {
            "type": "string",
            "enum": [
                "Open Now", "Opens Soon", "Watchlist - Date TBD",
                "Rolling - No Fixed Deadline", "Closed - Next Cycle",
            ],
        },
        "priority": {"type": "string", "enum": ["High", "Medium", "Low"]},
        "deadline": {"type": ["string", "null"], "description": "YYYY-MM-DD or null"},
        "link": {"type": "string"},
        "why_it_matters": {"type": "string"},
    },
    "required": [
        "name", "company", "track", "program_type", "freshman_eligible",
        "status", "priority", "deadline", "link", "why_it_matters",
    ],
    "additionalProperties": False,
}

TIER_UPDATE_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "description": "must exactly match an existing row's Name"},
        "new_status": {
            "type": "string",
            "enum": [
                "Open Now", "Opens Soon", "Watchlist - Date TBD",
                "Rolling - No Fixed Deadline", "Closed - Next Cycle",
            ],
        },
        "new_deadline": {"type": ["string", "null"]},
        "new_why_it_matters": {"type": "string"},
    },
    "required": ["name", "new_status", "new_why_it_matters"],
    "additionalProperties": False,
}

TIER_RESEARCH_SCHEMA = {
    "type": "object",
    "properties": {
        "updates": {"type": "array", "items": TIER_UPDATE_SCHEMA},
        "new_rows": {"type": "array", "items": TIER_ROW_SCHEMA},
        "confirmed_discontinued": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Names of existing rows where you verified via web_search that the program has been fully discontinued (not just this cycle closed).",
        },
    },
    "required": ["updates", "new_rows", "confirmed_discontinued"],
    "additionalProperties": False,
}

TIP_ROW_SCHEMA = {
    "type": "object",
    "properties": {
        "tip": {"type": "string"},
        "source_type": {
            "type": "string",
            "enum": ["Career Center/Official", "Creator/Social", "Community Forum"],
        },
        "source_name": {"type": "string"},
        "link": {"type": "string"},
    },
    "required": ["tip", "source_type", "source_name", "link"],
    "additionalProperties": False,
}

TIP_RESEARCH_SCHEMA = {
    "type": "object",
    "properties": {
        "new_tips": {"type": "array", "items": TIP_ROW_SCHEMA},
    },
    "required": ["new_tips"],
    "additionalProperties": False,
}
