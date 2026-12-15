"""Thin wrapper over the Notion REST API - no SDK, just urllib (mirrors the
pattern used in the `newsproject` repo's sync_notion.py).
"""

import json
import os
import urllib.error
import urllib.request

NOTION_VERSION = "2026-12-01"
NOTION_TOKEN = os.environ.get("NOTION_TOKEN")


def _headers():
    return {
        "Authorization": f"Bearer {NOTION_TOKEN}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }


def _request(method, path, payload=None):
    url = f"https://api.notion.com/v1/{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=_headers())
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Notion API {method} {path} failed: {e.code} {body[:500]}") from e


def query_data_source(data_source_id, archive_status="active"):
    """Returns the full list of rows (paginating as needed). Each row is a
    raw Notion page object; use row["properties"] to read values."""
    results = []
    cursor = None
    while True:
        payload = {"page_size": 100, "archive_status": archive_status}
        if cursor:
            payload["start_cursor"] = cursor
        data = _request("POST", f"data_sources/{data_source_id}/query", payload)
        results.extend(data.get("results", []))
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
        if not cursor:
            break
    return results


def create_page(data_source_id, properties):
    payload = {
        "parent": {"type": "data_source_id", "data_source_id": data_source_id},
        "properties": properties,
    }
    return _request("POST", "pages", payload)


def update_page(page_id, properties):
    return _request("PATCH", f"pages/{page_id}", {"properties": properties})


def trash_page(page_id):
    return _request("PATCH", f"pages/{page_id}", {"in_trash": True})


# --- property value builders (Notion's API shapes, not ours) ---

def title(text):
    return {"title": [{"type": "text", "text": {"content": text[:2000]}}]}


def rich_text(text):
    return {"rich_text": [{"type": "text", "text": {"content": (text or "")[:2000]}}]}


def select(name):
    return {"select": {"name": name}} if name else {"select": None}


def status(name):
    return {"status": {"name": name}}


def checkbox(value):
    return {"checkbox": bool(value)}


def url(value):
    return {"url": value or None}


def date(iso_date):
    return {"date": {"start": iso_date}} if iso_date else {"date": None}


def get_prop_text(page, prop_name):
    """Best-effort plain-text read of a title/rich_text/select/status/url/checkbox/date property."""
    prop = page.get("properties", {}).get(prop_name)
    if not prop:
        return None
    t = prop.get("type")
    if t == "title":
        return "".join(b.get("plain_text", "") for b in prop.get("title", []))
    if t == "rich_text":
        return "".join(b.get("plain_text", "") for b in prop.get("rich_text", []))
    if t == "select":
        return (prop.get("select") or {}).get("name")
    if t == "status":
        return (prop.get("status") or {}).get("name")
    if t == "checkbox":
        return prop.get("checkbox")
    if t == "url":
        return prop.get("url")
    if t == "date":
        d = prop.get("date")
        return d.get("start") if d else None
    return None
