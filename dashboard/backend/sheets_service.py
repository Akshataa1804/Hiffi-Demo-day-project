"""Google Sheets API integration for automatic publishing tracking (duplicate-safe)."""
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from google.oauth2 import service_account
from googleapiclient.discovery import build

from db import get_db

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
HEADERS = [
    "Date", "Video Number", "Topic", "Video Title", "Instagram Account",
    "Caption", "Hashtags", "Video File Location", "Instagram Post ID",
    "Instagram Post URL", "Scheduled Date & Time", "Actual Publishing Date & Time",
    "Publishing Status", "Source Channel / Creator", "Relevant Source URL",
]


def extract_sheet_id(raw_value: str) -> str:
    """Extract spreadsheet ID from a full Google Sheets URL or return raw ID."""
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", raw_value or "")
    return m.group(1) if m else (raw_value or "").strip()


def get_sheet_url() -> str:
    sid = extract_sheet_id(os.getenv("GOOGLE_SHEET_ID", ""))
    return f"https://docs.google.com/spreadsheets/d/{sid}" if sid else ""


def _service():
    sa_path = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    sid = extract_sheet_id(os.getenv("GOOGLE_SHEET_ID", ""))
    if not sa_path or not sid or not Path(sa_path).exists():
        return None, ""
    creds = service_account.Credentials.from_service_account_file(sa_path, scopes=SCOPES)
    return build("sheets", "v4", credentials=creds, cache_discovery=False), sid


def _ensure_headers(svc, sid: str):
    res = svc.spreadsheets().values().get(spreadsheetId=sid, range="A1:O1").execute()
    if not res.get("values"):
        svc.spreadsheets().values().update(
            spreadsheetId=sid, range="A1:O1", valueInputOption="RAW", body={"values": [HEADERS]}
        ).execute()


def sync_post(scheduled_post_id: int):
    """Append or update the tracking row for a scheduled/published Instagram post."""
    svc, sid = _service()
    if not svc:
        return {"synced": False, "reason": "Google Sheets credentials or Sheet ID not configured"}

    with get_db() as conn:
        row = conn.execute(
            """SELECT sp.*, vj.date AS video_date, vj.post_number, vj.title AS video_title,
                      vj.caption, vj.hashtags, vj.output_file, vj.source_credit, vj.source_video_url,
                      dt.title AS topic_title, dt.source_links_json,
                      ia.username AS ig_username,
                      ss.sheet_row_number
               FROM scheduled_posts sp
               JOIN video_jobs vj ON vj.id = sp.job_id
               LEFT JOIN daily_topics dt ON dt.id = vj.topic_id
               JOIN instagram_accounts ia ON ia.id = sp.ig_account_id
               LEFT JOIN sheet_sync ss ON ss.scheduled_post_id = sp.id
               WHERE sp.id = ?""",
            (scheduled_post_id,),
        ).fetchone()
    if not row:
        return {"synced": False, "reason": "Scheduled post not found"}
    row = dict(row)

    source_links = json.loads(row.get("source_links_json") or "[]")
    source_url = row.get("source_video_url") or (source_links[0] if source_links else "")
    values = [[
        row["video_date"],
        f"{int(row['post_number']):02d}",
        row.get("topic_title") or row["video_title"],
        row["video_title"],
        f"@{row['ig_username']}",
        row.get("caption", ""),
        row.get("hashtags", ""),
        row.get("output_file", ""),
        row.get("ig_media_id", ""),
        row.get("ig_permalink", ""),
        row.get("scheduled_at", ""),
        row.get("published_at", ""),
        row.get("status", ""),
        row.get("source_credit", ""),
        source_url,
    ]]

    _ensure_headers(svc, sid)
    if row.get("sheet_row_number"):
        rnum = int(row["sheet_row_number"])
        svc.spreadsheets().values().update(
            spreadsheetId=sid, range=f"A{rnum}:O{rnum}", valueInputOption="USER_ENTERED", body={"values": values}
        ).execute()
    else:
        appended = svc.spreadsheets().values().append(
            spreadsheetId=sid, range="A:O", valueInputOption="USER_ENTERED", insertDataOption="INSERT_ROWS", body={"values": values}
        ).execute()
        updated_range = appended.get("updates", {}).get("updatedRange", "")
        m = re.search(r"!A(\d+):", updated_range)
        rnum = int(m.group(1)) if m else 2
        with get_db() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO sheet_sync (scheduled_post_id, sheet_row_number, last_synced_at, status) VALUES (?, ?, ?, 'synced')",
                (scheduled_post_id, rnum, datetime.now(timezone.utc).isoformat()),
            )
    return {"synced": True, "sheet_row": rnum, "sheet_url": get_sheet_url()}
