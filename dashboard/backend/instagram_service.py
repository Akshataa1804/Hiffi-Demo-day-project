"""Meta Instagram Graph API integration (Resumable Reels upload) & APScheduler."""
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from apscheduler.schedulers.background import BackgroundScheduler

import sheets_service
from db import get_db

GRAPH_BASE = "https://graph.facebook.com/v21.0"
WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
SCHEDULER = BackgroundScheduler()


def start_scheduler():
    """Start APScheduler and re-register pending scheduled posts from SQLite."""
    if not SCHEDULER.running:
        SCHEDULER.start()
    with get_db() as conn:
        rows = conn.execute("SELECT id, scheduled_at FROM scheduled_posts WHERE status = 'scheduled'").fetchall()
    for r in rows:
        _schedule_job(r["id"], r["scheduled_at"])


def _schedule_job(post_id: int, scheduled_at_iso: str):
    run_dt = datetime.fromisoformat(scheduled_at_iso.replace("Z", "+00:00"))
    if run_dt.tzinfo is None:
        run_dt = run_dt.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    if run_dt <= now:
        run_dt = now
    SCHEDULER.add_job(publish_scheduled_post, "date", run_date=run_dt, args=[post_id], id=f"ig_post_{post_id}", replace_existing=True)


def connect_account_with_token(access_token: str):
    """Discover Instagram Professional Account(s) linked to the user's Facebook Pages."""
    with httpx.Client(timeout=30) as client:
        pages_resp = client.get(f"{GRAPH_BASE}/me/accounts", params={
            "fields": "id,name,instagram_business_account{id,username}",
            "access_token": access_token,
        })
        if pages_resp.status_code != 200:
            raise RuntimeError(f"Meta API error: {pages_resp.text}")
        pages = pages_resp.json().get("data", [])

    connected = []
    with get_db() as conn:
        existing_count = conn.execute("SELECT COUNT(*) AS c FROM instagram_accounts").fetchone()["c"]
        for page in pages:
            ig = page.get("instagram_business_account")
            if not ig:
                continue
            is_def = 1 if existing_count == 0 and len(connected) == 0 else 0
            conn.execute(
                """INSERT INTO instagram_accounts (ig_user_id, username, page_id, access_token, is_default)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(ig_user_id) DO UPDATE SET username=excluded.username, page_id=excluded.page_id, access_token=excluded.access_token""",
                (ig["id"], ig.get("username", ig["id"]), page["id"], access_token, is_def),
            )
            connected.append({"ig_user_id": ig["id"], "username": ig.get("username", ig["id"])})
    if not connected:
        raise RuntimeError("No Instagram Professional (Business/Creator) account linked to your Facebook Pages was found.")
    return connected


def list_accounts():
    """Return connected Instagram accounts (without exposing raw tokens)."""
    with get_db() as conn:
        rows = conn.execute("SELECT id, ig_user_id, username, page_id, token_expires_at, is_default, created_at FROM instagram_accounts").fetchall()
    return [dict(r) for r in rows]


def create_scheduled_post(job_id: int, ig_account_id: int, scheduled_at: str):
    """Create or reschedule an Instagram post for an approved video job."""
    with get_db() as conn:
        job = conn.execute("SELECT * FROM video_jobs WHERE id = ?", (job_id,)).fetchone()
        if not job or not job["approved"]:
            raise RuntimeError("Video must be approved before scheduling on Instagram.")
        acc = conn.execute("SELECT * FROM instagram_accounts WHERE id = ?", (ig_account_id,)).fetchone()
        if not acc:
            raise RuntimeError("Selected Instagram account not found.")
        job_acc_id = job["account_id"] or 1
        existing = conn.execute("SELECT id FROM scheduled_posts WHERE job_id = ? AND status IN ('scheduled', 'failed')", (job_id,)).fetchone()
        if existing:
            post_id = existing["id"]
            conn.execute(
                "UPDATE scheduled_posts SET account_id=?, ig_account_id=?, scheduled_at=?, status='scheduled', error_message='', updated_at=datetime('now') WHERE id=?",
                (job_acc_id, ig_account_id, scheduled_at, post_id),
            )
        else:
            cur = conn.execute(
                "INSERT INTO scheduled_posts (account_id, job_id, ig_account_id, scheduled_at, status) VALUES (?, ?, ?, ?, 'scheduled')",
                (job_acc_id, job_id, ig_account_id, scheduled_at),
            )
            post_id = cur.lastrowid
    _schedule_job(post_id, scheduled_at)
    try:
        sheets_service.sync_post(post_id)
    except Exception:
        pass
    return get_scheduled_post(post_id)


def publish_scheduled_post(post_id: int):
    """Upload local MP4 via Meta Resumable Upload and publish the Reel."""
    with get_db() as conn:
        row = conn.execute(
            """SELECT sp.*, vj.output_file, vj.caption, vj.hashtags,
                      ia.ig_user_id, ia.access_token
               FROM scheduled_posts sp
               JOIN video_jobs vj ON vj.id = sp.job_id
               JOIN instagram_accounts ia ON ia.id = sp.ig_account_id
               WHERE sp.id = ?""",
            (post_id,),
        ).fetchone()
        if not row or row["status"] == "cancelled":
            return
        row = dict(row)
        conn.execute("UPDATE scheduled_posts SET status='uploading', updated_at=datetime('now') WHERE id=?", (post_id,))

    mp4_path = WORKSPACE_ROOT / row["output_file"]
    if not mp4_path.exists():
        _mark_failed(post_id, f"MP4 file not found: {mp4_path}")
        return

    full_caption = f"{row['caption']}\n\n{row['hashtags']}".strip()
    token = row["access_token"]
    ig_user_id = row["ig_user_id"]

    try:
        with httpx.Client(timeout=180) as client:
            # 1. Initialize Resumable Upload container
            init_resp = client.post(f"{GRAPH_BASE}/{ig_user_id}/media", data={
                "media_type": "REELS",
                "upload_type": "resumable",
                "caption": full_caption,
                "access_token": token,
            })
            if init_resp.status_code != 200:
                raise RuntimeError(f"Container init failed: {init_resp.text}")
            init_data = init_resp.json()
            container_id = init_data["id"]
            upload_uri = init_data["uri"]

            with get_db() as conn:
                conn.execute("UPDATE scheduled_posts SET container_id=?, updated_at=datetime('now') WHERE id=?", (container_id, post_id))

            # 2. Upload binary MP4 bytes
            mp4_bytes = mp4_path.read_bytes()
            up_resp = client.post(
                upload_uri,
                headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(mp4_bytes))},
                content=mp4_bytes,
            )
            if up_resp.status_code not in (200, 201):
                raise RuntimeError(f"Resumable upload failed: {up_resp.text}")

            # 3. Poll container status until FINISHED
            for _ in range(30):
                st_resp = client.get(f"{GRAPH_BASE}/{container_id}", params={"fields": "status_code", "access_token": token})
                st = st_resp.json().get("status_code")
                if st == "FINISHED":
                    break
                if st == "ERROR":
                    raise RuntimeError(f"Instagram video processing error: {st_resp.text}")
                time.sleep(3)

            # 4. Publish Reel
            with get_db() as conn:
                conn.execute("UPDATE scheduled_posts SET status='publishing', updated_at=datetime('now') WHERE id=?", (post_id,))
            pub_resp = client.post(f"{GRAPH_BASE}/{ig_user_id}/media_publish", data={
                "creation_id": container_id,
                "access_token": token,
            })
            if pub_resp.status_code != 200:
                raise RuntimeError(f"Publish failed: {pub_resp.text}")
            ig_media_id = pub_resp.json()["id"]

            # 5. Fetch permalink
            link_resp = client.get(f"{GRAPH_BASE}/{ig_media_id}", params={"fields": "permalink", "access_token": token})
            permalink = link_resp.json().get("permalink", "")

        published_at = datetime.now(timezone.utc).isoformat()
        with get_db() as conn:
            conn.execute(
                "UPDATE scheduled_posts SET ig_media_id=?, ig_permalink=?, status='published', published_at=?, updated_at=datetime('now') WHERE id=?",
                (ig_media_id, permalink, published_at, post_id),
            )
        sheets_service.sync_post(post_id)
    except Exception as exc:
        _mark_failed(post_id, str(exc))


def _mark_failed(post_id: int, msg: str):
    with get_db() as conn:
        conn.execute("UPDATE scheduled_posts SET status='failed', error_message=?, updated_at=datetime('now') WHERE id=?", (msg, post_id))
    try:
        sheets_service.sync_post(post_id)
    except Exception:
        pass


def get_scheduled_post(post_id: int):
    with get_db() as conn:
        row = conn.execute(
            """SELECT sp.*, vj.title AS video_title, vj.post_number, vj.date AS video_date, vj.output_file,
                      ia.username AS ig_username
               FROM scheduled_posts sp
               JOIN video_jobs vj ON vj.id = sp.job_id
               JOIN instagram_accounts ia ON ia.id = sp.ig_account_id
               WHERE sp.id = ?""",
            (post_id,),
        ).fetchone()
    return dict(row) if row else None


def list_scheduled_posts(account_id: int | None = None):
    with get_db() as conn:
        if account_id is not None:
            rows = conn.execute(
                """SELECT sp.*, vj.title AS video_title, vj.post_number, vj.date AS video_date, vj.output_file,
                          ia.username AS ig_username
                   FROM scheduled_posts sp
                   JOIN video_jobs vj ON vj.id = sp.job_id
                   JOIN instagram_accounts ia ON ia.id = sp.ig_account_id
                   WHERE sp.account_id = ?
                   ORDER BY sp.scheduled_at DESC""",
                (account_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT sp.*, vj.title AS video_title, vj.post_number, vj.date AS video_date, vj.output_file,
                          ia.username AS ig_username
                   FROM scheduled_posts sp
                   JOIN video_jobs vj ON vj.id = sp.job_id
                   JOIN instagram_accounts ia ON ia.id = sp.ig_account_id
                   ORDER BY sp.scheduled_at DESC"""
            ).fetchall()
    return [dict(r) for r in rows]
