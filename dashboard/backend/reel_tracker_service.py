"""Reels Upload & Publishing Tracker combining auto-tracked generated/scheduled reels and manual rows."""
import json
from datetime import date
from typing import Optional

import account_service
from db import get_db


def sync_auto_tracked(account_id: int) -> None:
    """Sync completed video_jobs, multi-platform variants, and scheduled IG posts for an account."""
    with get_db() as conn:
        existing = {
            r["source_ref_key"]: dict(r)
            for r in conn.execute(
                "SELECT id, source_ref_key, is_deleted, status, uploaded_link, caption FROM reel_tracker_entries WHERE account_id = ? AND source_ref_key != ''",
                (account_id,),
            ).fetchall()
        }

        # 1. Sync scheduled / published Instagram posts (highest priority status + permalink)
        sched_rows = conn.execute(
            """SELECT sp.*, vj.date AS job_date, vj.title AS job_title, vj.caption AS job_caption,
                      vj.hashtags AS job_hashtags, vj.source_video_url, vj.output_file,
                      dt.source_links_json
               FROM scheduled_posts sp
               JOIN video_jobs vj ON vj.id = sp.job_id
               LEFT JOIN daily_topics dt ON dt.id = vj.topic_id
               WHERE sp.account_id = ?""",
            (account_id,),
        ).fetchall()
        scheduled_job_ids = set()
        for r in sched_rows:
            scheduled_job_ids.add(r["job_id"])
            ref_key = f"sched:{r['id']}"
            links = json.loads(r["source_links_json"] or "[]")
            orig = r["source_video_url"] or (links[0] if links else "")
            cap = f"{r['job_caption'] or ''}\n{r['job_hashtags'] or ''}".strip()
            st = "published" if r["status"] == "published" else ("scheduled" if r["status"] == "scheduled" else r["status"])
            dt_str = (r["published_at"] or r["scheduled_at"] or r["job_date"] or "")[:10]
            if ref_key in existing:
                if not existing[ref_key]["is_deleted"]:
                    conn.execute(
                        """UPDATE reel_tracker_entries
                           SET status=?, uploaded_link=COALESCE(NULLIF(?, ''), uploaded_link),
                               caption=CASE WHEN caption='' THEN ? ELSE caption END,
                               updated_at=datetime('now')
                           WHERE id=?""",
                        (st, r["ig_permalink"] or "", cap, existing[ref_key]["id"]),
                    )
            else:
                conn.execute(
                    """INSERT INTO reel_tracker_entries
                       (account_id, date, platform, title, caption, original_link, uploaded_link, output_file, status, source_type, source_ref_key)
                       VALUES (?, ?, 'instagram', ?, ?, ?, ?, ?, ?, 'auto', ?)""",
                    (account_id, dt_str, r["job_title"], cap, orig, r["ig_permalink"] or "", r["output_file"] or "", st, ref_key),
                )

        # 2. Sync completed video_jobs not already represented by a scheduled_post or promoted variant
        promoted_jids = {
            r["video_job_id"]
            for r in conn.execute("SELECT video_job_id FROM platform_variants WHERE video_job_id IS NOT NULL").fetchall()
        }
        job_rows = conn.execute(
            """SELECT vj.*, dt.source_links_json
               FROM video_jobs vj LEFT JOIN daily_topics dt ON dt.id = vj.topic_id
               WHERE vj.account_id = ? AND vj.status = 'completed'""",
            (account_id,),
        ).fetchall()
        for j in job_rows:
            if j["id"] in scheduled_job_ids or j["id"] in promoted_jids:
                continue
            ref_key = f"job:{j['id']}"
            if ref_key in existing:
                continue
            links = json.loads(j["source_links_json"] or "[]")
            orig = j["source_video_url"] or (links[0] if links else "")
            cap = f"{j['caption'] or ''}\n{j['hashtags'] or ''}".strip()
            conn.execute(
                """INSERT INTO reel_tracker_entries
                   (account_id, date, platform, title, caption, original_link, uploaded_link, output_file, status, source_type, source_ref_key)
                   VALUES (?, ?, 'instagram', ?, ?, ?, '', ?, 'generated', 'auto', ?)""",
                (account_id, j["date"], j["title"], cap, orig, j["output_file"] or "", ref_key),
            )

        # 3. Sync completed Multi-Platform Studio variants
        var_rows = conn.execute(
            """SELECT pv.*, cc.date, cc.title AS central_title, cc.source_video_url,
                      COALESCE(dt.source_links_json, '[]') AS source_links_json
               FROM platform_variants pv
               JOIN central_content cc ON cc.id = pv.central_id
               LEFT JOIN daily_topics dt ON dt.id = cc.topic_id
               WHERE cc.account_id = ? AND pv.status = 'completed'""",
            (account_id,),
        ).fetchall()
        for v in var_rows:
            ref_key = f"variant:{v['id']}"
            links = json.loads(v["source_links_json"] or "[]")
            orig = v["source_video_url"] or (links[0] if links else "")
            cap = f"{v['caption'] or ''}\n{v['hashtags'] or ''}".strip()
            st = v["publishing_status"] if v["publishing_status"] in ("scheduled", "published", "uploaded") else "generated"
            if ref_key in existing:
                if not existing[ref_key]["is_deleted"]:
                    conn.execute(
                        "UPDATE reel_tracker_entries SET status=?, updated_at=datetime('now') WHERE id=?",
                        (st, existing[ref_key]["id"]),
                    )
            else:
                conn.execute(
                    """INSERT INTO reel_tracker_entries
                       (account_id, date, platform, title, caption, original_link, uploaded_link, output_file, status, source_type, source_ref_key)
                       VALUES (?, ?, ?, ?, ?, ?, '', ?, ?, 'auto', ?)""",
                    (account_id, v["date"], v["platform"], v["title"] or v["central_title"], cap, orig, v["output_file"] or "", st, ref_key),
                )


def list_entries(account_id: Optional[int] = None) -> dict:
    """Sync auto-tracked reels and return all non-deleted tracker rows + summary counts."""
    aid = account_service.resolve_account_id(account_id=account_id)
    sync_auto_tracked(aid)
    with get_db() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                """SELECT * FROM reel_tracker_entries
                   WHERE account_id = ? AND is_deleted = 0
                   ORDER BY date DESC, id DESC""",
                (aid,),
            ).fetchall()
        ]
    uploaded_count = sum(1 for r in rows if r["status"] in ("uploaded", "published") or bool(r["uploaded_link"]))
    scheduled_count = sum(1 for r in rows if r["status"] == "scheduled")
    generated_count = sum(1 for r in rows if r["status"] == "generated")
    return {
        "total": len(rows),
        "uploaded_count": uploaded_count,
        "scheduled_count": scheduled_count,
        "generated_count": generated_count,
        "entries": rows,
    }


def add_manual_entry(
    account_id: Optional[int],
    entry_date: str,
    platform: str,
    title: str,
    caption: str,
    original_link: str = "",
    uploaded_link: str = "",
    status: str = "uploaded",
) -> dict:
    aid = account_service.resolve_account_id(account_id=account_id)
    dt = entry_date or date.today().isoformat()
    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO reel_tracker_entries
               (account_id, date, platform, title, caption, original_link, uploaded_link, status, source_type)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'manual')""",
            (aid, dt, platform or "instagram", title.strip(), caption.strip(), original_link.strip(), uploaded_link.strip(), status or "uploaded"),
        )
        eid = cur.lastrowid
        row = dict(conn.execute("SELECT * FROM reel_tracker_entries WHERE id = ?", (eid,)).fetchone())
    return row


def update_entry(entry_id: int, **fields) -> Optional[dict]:
    allowed = {"date", "platform", "title", "caption", "original_link", "uploaded_link", "status"}
    updates, params = ["updated_at = datetime('now')"], []
    for k, v in fields.items():
        if k in allowed and v is not None:
            updates.append(f"{k} = ?")
            params.append(v)
    if len(updates) == 1:
        return None
    params.append(entry_id)
    with get_db() as conn:
        conn.execute(f"UPDATE reel_tracker_entries SET {', '.join(updates)} WHERE id = ?", params)
        row = conn.execute("SELECT * FROM reel_tracker_entries WHERE id = ?", (entry_id,)).fetchone()
    return dict(row) if row else None


def delete_entry(entry_id: int) -> dict:
    with get_db() as conn:
        row = conn.execute("SELECT id, source_type FROM reel_tracker_entries WHERE id = ?", (entry_id,)).fetchone()
        if not row:
            return {"ok": False}
        if row["source_type"] == "auto":
            conn.execute("UPDATE reel_tracker_entries SET is_deleted = 1, updated_at = datetime('now') WHERE id = ?", (entry_id,))
        else:
            conn.execute("DELETE FROM reel_tracker_entries WHERE id = ?", (entry_id,))
    return {"ok": True}
