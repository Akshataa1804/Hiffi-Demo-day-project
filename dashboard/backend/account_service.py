"""Account management, profile synthesis, and workspace-scoped state for the 4 Hiffi channels."""
import json
from datetime import date
from typing import Optional

from db import get_db

ACCOUNT_SLUGS = ("official_hiphop", "raphop_official", "atlanta_hiphop", "hiphop_snippets")


def _hydrate_account(row) -> dict:
    d = dict(row)
    d["strategy_profile"] = json.loads(d.pop("strategy_profile_json", "{}") or "{}")
    d["research_prefs"] = json.loads(d.pop("research_prefs_json", "{}") or "{}")
    d["generation_settings"] = json.loads(d.pop("generation_settings_json", "{}") or "{}")
    return d


def list_accounts(when: Optional[str] = None) -> list[dict]:
    """Return all active accounts enriched with training & daily cycle counts."""
    target_date = when or date.today().isoformat()
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM accounts WHERE is_active = 1 ORDER BY id ASC").fetchall()
        out = []
        for r in rows:
            acc = _hydrate_account(r)
            aid = acc["id"]
            topics_count = conn.execute(
                "SELECT COUNT(*) AS c FROM daily_topics WHERE account_id = ? AND date = ?", (aid, target_date)
            ).fetchone()["c"]
            approved_count = conn.execute(
                "SELECT COUNT(*) AS c FROM daily_topics WHERE account_id = ? AND date = ? AND status = 'approved'",
                (aid, target_date),
            ).fetchone()["c"]
            jobs_completed = conn.execute(
                "SELECT COUNT(*) AS c FROM video_jobs WHERE account_id = ? AND status = 'completed'", (aid,)
            ).fetchone()["c"]
            hist_count = conn.execute(
                "SELECT COUNT(*) AS c FROM account_historical_posts WHERE account_id = ? AND assignment_status = 'assigned'",
                (aid,),
            ).fetchone()["c"]
            docs_count = conn.execute(
                "SELECT COUNT(*) AS c FROM account_reference_docs WHERE account_id = ?", (aid,)
            ).fetchone()["c"]
            run_row = conn.execute(
                "SELECT status, progress_pct, stage_detail, error_message FROM account_daily_runs WHERE account_id = ? AND cycle_date = ?",
                (aid, target_date),
            ).fetchone()
            acc["stats"] = {
                "topics_today": topics_count,
                "approved_today": approved_count,
                "videos_generated": jobs_completed,
                "historical_posts": hist_count,
                "reference_docs": docs_count,
                "run_status": run_row["status"] if run_row else "idle",
                "run_progress": run_row["progress_pct"] if run_row else 0,
                "run_detail": run_row["stage_detail"] if run_row else "",
                "run_error": run_row["error_message"] if run_row else "",
            }
            out.append(acc)
        return out


def get_account(account_id_or_slug) -> Optional[dict]:
    """Fetch a single account by integer ID or slug."""
    with get_db() as conn:
        if isinstance(account_id_or_slug, int) or str(account_id_or_slug).isdigit():
            row = conn.execute("SELECT * FROM accounts WHERE id = ?", (int(account_id_or_slug),)).fetchone()
        else:
            row = conn.execute("SELECT * FROM accounts WHERE slug = ?", (str(account_id_or_slug),)).fetchone()
    return _hydrate_account(row) if row else None


def resolve_account_id(account_id: Optional[int] = None, account_slug: Optional[str] = None) -> int:
    """Resolve an account ID, falling back to official_hiphop for backwards compatibility."""
    if account_id is not None:
        acc = get_account(account_id)
        if acc:
            return acc["id"]
    if account_slug:
        acc = get_account(account_slug)
        if acc:
            return acc["id"]
    default_acc = get_account("official_hiphop")
    return default_acc["id"] if default_acc else 1


def update_account_settings(
    account_id: int,
    description: Optional[str] = None,
    identity_summary: Optional[str] = None,
    research_prefs: Optional[dict] = None,
    generation_settings: Optional[dict] = None,
    strategy_profile: Optional[dict] = None,
    ig_account_id: Optional[int] = None,
) -> Optional[dict]:
    """Update per-account preferences, identity, or generation settings."""
    acc = get_account(account_id)
    if not acc:
        return None
    updates, params = ["updated_at = datetime('now')"], []
    if description is not None:
        updates.append("description = ?")
        params.append(description)
    if identity_summary is not None:
        updates.append("identity_summary = ?")
        params.append(identity_summary)
    if research_prefs is not None:
        merged = {**acc["research_prefs"], **research_prefs}
        updates.append("research_prefs_json = ?")
        params.append(json.dumps(merged))
    if generation_settings is not None:
        merged = {**acc["generation_settings"], **generation_settings}
        updates.append("generation_settings_json = ?")
        params.append(json.dumps(merged))
    if strategy_profile is not None:
        merged = {**acc["strategy_profile"], **strategy_profile}
        updates.append("strategy_profile_json = ?")
        params.append(json.dumps(merged))
    if ig_account_id is not None:
        updates.append("ig_account_id = ?")
        params.append(ig_account_id)
    params.append(account_id)
    with get_db() as conn:
        conn.execute(f"UPDATE accounts SET {', '.join(updates)} WHERE id = ?", params)
    return get_account(account_id)


def get_account_overview(account_id: int, when: Optional[str] = None) -> dict:
    """Return overview metrics strictly scoped to one account."""
    target_date = when or date.today().isoformat()
    month_prefix = target_date[:7]
    acc = get_account(account_id)
    if not acc:
        raise ValueError("Account not found")

    with get_db() as conn:
        topics_total = conn.execute(
            "SELECT COUNT(*) AS c FROM daily_topics WHERE date = ? AND account_id = ?", (target_date, account_id)
        ).fetchone()["c"]
        topics_approved = conn.execute(
            "SELECT COUNT(*) AS c FROM daily_topics WHERE date = ? AND account_id = ? AND status IN ('selected','approved')",
            (target_date, account_id),
        ).fetchone()["c"]
        jobs_generating = conn.execute(
            "SELECT COUNT(*) AS c FROM video_jobs WHERE date = ? AND account_id = ? AND status IN ('queued','researching','downloading','transcribing','editing','rendering')",
            (target_date, account_id),
        ).fetchone()["c"]
        jobs_completed = conn.execute(
            "SELECT COUNT(*) AS c FROM video_jobs WHERE date = ? AND account_id = ? AND status = 'completed'",
            (target_date, account_id),
        ).fetchone()["c"]
        jobs_awaiting_approval = conn.execute(
            "SELECT COUNT(*) AS c FROM video_jobs WHERE date = ? AND account_id = ? AND status = 'completed' AND approved = 0",
            (target_date, account_id),
        ).fetchone()["c"]
        jobs_failed = conn.execute(
            "SELECT COUNT(*) AS c FROM video_jobs WHERE date = ? AND account_id = ? AND status = 'failed'",
            (target_date, account_id),
        ).fetchone()["c"]
        ig_scheduled = conn.execute(
            "SELECT COUNT(*) AS c FROM scheduled_posts WHERE account_id = ? AND status = 'scheduled'", (account_id,)
        ).fetchone()["c"]
        ig_published = conn.execute(
            "SELECT COUNT(*) AS c FROM scheduled_posts WHERE account_id = ? AND status = 'published'", (account_id,)
        ).fetchone()["c"]
        month_total = conn.execute(
            "SELECT COUNT(*) AS c FROM video_jobs WHERE date LIKE ? AND account_id = ? AND status = 'completed'",
            (f"{month_prefix}%", account_id),
        ).fetchone()["c"]
        hist_total = conn.execute(
            "SELECT COUNT(*) AS c FROM account_historical_posts WHERE account_id = ? AND assignment_status = 'assigned'",
            (account_id,),
        ).fetchone()["c"]
        flagged_total = conn.execute(
            "SELECT COUNT(*) AS c FROM account_historical_posts WHERE assignment_status = 'needs_review'",
        ).fetchone()["c"]

    return {
        "account": acc,
        "date": target_date,
        "topics_total": topics_total,
        "topics_selected": topics_approved,
        "jobs_generating": jobs_generating,
        "jobs_completed": jobs_completed,
        "jobs_awaiting_approval": jobs_awaiting_approval,
        "jobs_failed": jobs_failed,
        "ig_scheduled": ig_scheduled,
        "ig_published": ig_published,
        "month_total": month_total,
        "historical_posts_count": hist_total,
        "flagged_review_count": flagged_total,
    }


def list_historical_posts(account_id: int, limit: int = 100, offset: int = 0) -> dict:
    """List imported historical posts belonging to a specific account."""
    with get_db() as conn:
        total = conn.execute(
            "SELECT COUNT(*) AS c FROM account_historical_posts WHERE account_id = ? AND assignment_status = 'assigned'",
            (account_id,),
        ).fetchone()["c"]
        rows = conn.execute(
            """SELECT * FROM account_historical_posts
               WHERE account_id = ? AND assignment_status = 'assigned'
               ORDER BY id DESC LIMIT ? OFFSET ?""",
            (account_id, limit, offset),
        ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        d["artists"] = json.loads(d.pop("artists_json", "[]") or "[]")
        d["detected_handles"] = json.loads(d.pop("detected_handles_json", "[]") or "[]")
        items.append(d)
    return {"total": total, "items": items}


def list_reference_docs(account_id: int) -> list[dict]:
    """Return reference strategy documents uploaded/imported for an account."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, account_id, import_id, filename, file_hash, extracted_profile_json, substr(raw_text, 1, 2000) AS preview_text, created_at FROM account_reference_docs WHERE account_id = ? ORDER BY id DESC",
            (account_id,),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["extracted_profile"] = json.loads(d.pop("extracted_profile_json", "{}") or "{}")
        out.append(d)
    return out


def set_run_status(
    cycle_date: str,
    account_id: int,
    status: str,
    progress_pct: int = 0,
    stage_detail: str = "",
    generated_count: int = 0,
    error_message: str = "",
):
    """Upsert per-account generation cycle progress for UI polling/SSE."""
    with get_db() as conn:
        conn.execute(
            """INSERT INTO account_daily_runs
               (cycle_date, account_id, status, progress_pct, stage_detail, generated_count, error_message, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
               ON CONFLICT(cycle_date, account_id) DO UPDATE SET
                 status=excluded.status,
                 progress_pct=excluded.progress_pct,
                 stage_detail=excluded.stage_detail,
                 generated_count=excluded.generated_count,
                 error_message=excluded.error_message,
                 updated_at=datetime('now')""",
            (cycle_date, account_id, status, progress_pct, stage_detail, generated_count, error_message),
        )
