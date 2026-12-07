"""FastAPI backend for the Hiffi Automated Content Generation & Publishing Dashboard."""
import asyncio
import json
from datetime import date
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

import account_service
import hiffi_bridge as bridge
import instagram_service
import intelligence_service
import platform_engine
import reel_tracker_service
import research_engine
import sheets_service
import training_importer
import video_worker
from db import get_db, init_db
from platform_profiles import PLATFORM_PROFILES

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(WORKSPACE_ROOT / ".env")

app = FastAPI(title="Hiffi Content Dashboard API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    init_db()
    instagram_service.start_scheduler()


class TopicPatch(BaseModel):
    status: Optional[str] = None
    title: Optional[str] = None
    suggested_format: Optional[str] = None


class ApproveTopicsRequest(BaseModel):
    date: Optional[str] = None
    account_id: Optional[int] = None
    topic_ids: list[int]


class AccountSettingsPatch(BaseModel):
    description: Optional[str] = None
    identity_summary: Optional[str] = None
    research_prefs: Optional[dict] = None
    generation_settings: Optional[dict] = None
    ig_account_id: Optional[int] = None


class ReviewActionRequest(BaseModel):
    action: str
    account_id: Optional[int] = None


@app.get("/api/health")
def health():
    return {"status": "ok", "workspace": str(WORKSPACE_ROOT)}


@app.get("/api/accounts")
def list_accounts(when: Optional[str] = None):
    return {"accounts": account_service.list_accounts(when)}


@app.get("/api/accounts/{account_id}")
def get_account_detail(account_id: int):
    acc = account_service.get_account(account_id)
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    return {"account": acc}


@app.patch("/api/accounts/{account_id}")
def patch_account(account_id: int, patch: AccountSettingsPatch):
    updated = account_service.update_account_settings(
        account_id,
        description=patch.description,
        identity_summary=patch.identity_summary,
        research_prefs=patch.research_prefs,
        generation_settings=patch.generation_settings,
        ig_account_id=patch.ig_account_id,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Account not found")
    return {"account": updated}


@app.get("/api/accounts/{account_id}/overview")
def account_overview(account_id: int, when: Optional[str] = None):
    try:
        data = account_service.get_account_overview(account_id, when)
        data["sheet_url"] = sheets_service.get_sheet_url()
        return data
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/accounts/{account_id}/history-posts")
def account_history_posts(account_id: int, limit: int = 100, offset: int = 0):
    return account_service.list_historical_posts(account_id, limit=limit, offset=offset)


@app.get("/api/accounts/{account_id}/reference-docs")
def account_reference_docs(account_id: int):
    return {"docs": account_service.list_reference_docs(account_id)}


@app.get("/api/training/imports")
def list_training_imports():
    return {"imports": training_importer.list_imports()}


@app.post("/api/training/import-xlsx")
async def import_training_xlsx(file: Optional[UploadFile] = File(None), local_path: str = Form("")):
    try:
        if file and file.filename:
            training_importer.IMPORTS_DIR.mkdir(parents=True, exist_ok=True)
            dest = training_importer.IMPORTS_DIR / Path(file.filename).name
            dest.write_bytes(await file.read())
            res = training_importer.import_shared_spreadsheet(dest, filename=file.filename)
        else:
            default_xlsx = Path(local_path) if local_path else Path.home() / "Downloads" / "Hiffi Work progress .xlsx"
            res = training_importer.import_shared_spreadsheet(default_xlsx)
        return {"ok": True, "import": res, "accounts": account_service.list_accounts()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/training/import-doc")
async def import_training_doc(
    account_id: int = Form(...),
    file: Optional[UploadFile] = File(None),
    local_path: str = Form(""),
):
    try:
        if file and file.filename:
            training_importer.IMPORTS_DIR.mkdir(parents=True, exist_ok=True)
            dest = training_importer.IMPORTS_DIR / Path(file.filename).name
            dest.write_bytes(await file.read())
            res = training_importer.import_reference_document(account_id, dest, filename=file.filename)
        else:
            default_pdf = Path(local_path) if local_path else Path.home() / "Downloads" / "Atlanta Hip hop channel Research- AK.pdf"
            res = training_importer.import_reference_document(account_id, default_pdf)
        return {"ok": True, "result": res, "accounts": account_service.list_accounts()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/training/review-queue")
def get_review_queue(limit: int = 100):
    return training_importer.list_flagged_records(limit=limit)


@app.post("/api/training/review-queue/{record_id}")
def resolve_review_item(record_id: int, req: ReviewActionRequest):
    try:
        return training_importer.resolve_flagged_record(record_id, req.action, req.account_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/settings")
def read_settings():
    return bridge.get_settings()


@app.get("/api/history")
def read_history(days: int = 30):
    return {"entries": bridge.get_history(days)}


@app.post("/api/research/generate")
def generate_topics(when: Optional[str] = None, force_refresh: bool = False, account_id: Optional[int] = None):
    target_date = when or date.today().isoformat()
    aid = account_service.resolve_account_id(account_id=account_id)
    topics = research_engine.generate_account_topics(aid, when=target_date, force_refresh=force_refresh)
    return {"date": target_date, "account_id": aid, "count": len(topics), "topics": topics}


@app.post("/api/accounts/{account_id}/topics/generate")
def generate_account_topics_endpoint(account_id: int, when: Optional[str] = None, force_refresh: bool = False):
    target_date = when or date.today().isoformat()
    try:
        topics = research_engine.generate_account_topics(account_id, when=target_date, force_refresh=force_refresh)
        return {"date": target_date, "account_id": account_id, "count": len(topics), "topics": topics}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/accounts/{account_id}/topics/regenerate-all")
def regenerate_account_all_topics(account_id: int, when: Optional[str] = None):
    target_date = when or date.today().isoformat()
    try:
        with get_db() as conn:
            ids = [
                r["id"]
                for r in conn.execute(
                    "SELECT id FROM daily_topics WHERE date = ? AND account_id = ? AND status != 'approved'",
                    (target_date, account_id),
                ).fetchall()
            ]
            if ids:
                ph = ",".join("?" for _ in ids)
                conn.execute(f"DELETE FROM global_topic_allocations WHERE topic_id IN ({ph})", ids)
                conn.execute(f"DELETE FROM daily_topics WHERE id IN ({ph})", ids)
        topics = research_engine.generate_account_topics(account_id, when=target_date, force_refresh=False)
        return {"date": target_date, "account_id": account_id, "count": len(topics), "topics": topics}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/research/generate-all")
def generate_all_accounts(when: Optional[str] = None, force_refresh: bool = False):
    target_date = when or date.today().isoformat()
    try:
        res = research_engine.generate_all_accounts_topics(when=target_date, force_refresh=force_refresh)
        return {**res, "account_list": account_service.list_accounts(target_date)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/research/allocations")
def list_global_allocations(when: Optional[str] = None):
    target_date = when or date.today().isoformat()
    with get_db() as conn:
        rows = conn.execute(
            """SELECT g.*, a.name AS account_name, a.slug AS account_slug
               FROM global_topic_allocations g JOIN accounts a ON a.id = g.account_id
               WHERE g.cycle_date = ? ORDER BY g.account_id ASC, g.id ASC""",
            (target_date,),
        ).fetchall()
    return {"date": target_date, "allocations": [dict(r) for r in rows]}


@app.get("/api/research/topics")
def get_topics(when: Optional[str] = None, account_id: Optional[int] = None):
    target_date = when or date.today().isoformat()
    return {"date": target_date, "account_id": account_id, "topics": research_engine.list_topics(target_date, account_id=account_id)}


@app.patch("/api/research/topics/{topic_id}")
def update_topic(topic_id: int, patch: TopicPatch):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM daily_topics WHERE id = ?", (topic_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Topic not found")
        updates, params = [], []
        if patch.status is not None:
            if patch.status not in ("candidate", "selected", "approved", "rejected"):
                raise HTTPException(status_code=400, detail="Invalid status")
            updates.append("status = ?")
            params.append(patch.status)
            alloc_status = "approved" if patch.status == "approved" else ("rejected" if patch.status == "rejected" else "recommended")
            conn.execute("UPDATE global_topic_allocations SET status = ? WHERE topic_id = ?", (alloc_status, topic_id))
        if patch.title is not None:
            updates.append("title = ?")
            params.append(patch.title)
        if patch.suggested_format is not None:
            updates.append("suggested_format = ?")
            params.append(patch.suggested_format)
        if updates:
            params.append(topic_id)
            conn.execute(f"UPDATE daily_topics SET {', '.join(updates)} WHERE id = ?", params)
    return {"ok": True, "topics": research_engine.list_topics(row["date"], account_id=row["account_id"])}


@app.post("/api/research/topics/{topic_id}/replace")
def replace_topic(topic_id: int):
    updated = research_engine.replace_topic(topic_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Topic not found or no unique replacement available")
    return updated


@app.post("/api/research/topics/{topic_id}/regenerate")
def regenerate_single_topic(topic_id: int):
    updated = research_engine.replace_topic(topic_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Topic not found or no unique replacement available")
    return updated


@app.post("/api/research/approve")
def approve_topics(req: ApproveTopicsRequest):
    target_date = req.date or date.today().isoformat()
    if not req.topic_ids:
        raise HTTPException(status_code=400, detail="Select at least 1 topic to approve")
    with get_db() as conn:
        if req.account_id is not None:
            conn.execute(
                "UPDATE daily_topics SET status = 'candidate' WHERE date = ? AND account_id = ? AND status IN ('selected', 'approved')",
                (target_date, req.account_id),
            )
            placeholders = ",".join("?" for _ in req.topic_ids)
            conn.execute(
                f"UPDATE daily_topics SET status = 'approved' WHERE date = ? AND account_id = ? AND id IN ({placeholders})",
                [target_date, req.account_id, *req.topic_ids],
            )
        else:
            conn.execute("UPDATE daily_topics SET status = 'candidate' WHERE date = ? AND status IN ('selected', 'approved')", (target_date,))
            placeholders = ",".join("?" for _ in req.topic_ids)
            conn.execute(f"UPDATE daily_topics SET status = 'approved' WHERE date = ? AND id IN ({placeholders})", [target_date, *req.topic_ids])
        placeholders = ",".join("?" for _ in req.topic_ids)
        conn.execute(f"UPDATE global_topic_allocations SET status = 'approved' WHERE topic_id IN ({placeholders})", req.topic_ids)
    return {"ok": True, "approved_count": len(req.topic_ids), "topics": research_engine.list_topics(target_date, account_id=req.account_id)}


class JobPatch(BaseModel):
    title: Optional[str] = None
    caption: Optional[str] = None
    hashtags: Optional[str] = None
    approved: Optional[bool] = None


@app.post("/api/production/generate")
def start_generation(when: Optional[str] = None, account_id: Optional[int] = None):
    target_date = when or date.today().isoformat()
    jobs = video_worker.enqueue_approved_topics(target_date, account_id=account_id)
    if not jobs:
        raise HTTPException(status_code=400, detail="No approved topics found for this date/account. Approve at least 1 topic first.")
    return {"date": target_date, "account_id": account_id, "jobs": jobs}


@app.post("/api/production/generate-one/{topic_id}")
def start_single_generation(topic_id: int):
    job = video_worker.enqueue_single_topic(topic_id)
    if not job:
        raise HTTPException(status_code=404, detail="Topic not found")
    return job


@app.get("/api/production/jobs")
def get_jobs(when: Optional[str] = None, account_id: Optional[int] = None):
    return {"jobs": video_worker.list_jobs(when, account_id=account_id)}


@app.get("/api/production/events")
async def production_events(when: Optional[str] = None, account_id: Optional[int] = None):
    async def event_generator():
        while True:
            yield {"event": "jobs", "data": json.dumps(video_worker.list_jobs(when, account_id=account_id))}
            await asyncio.sleep(1.5)
    return EventSourceResponse(event_generator())


@app.post("/api/production/jobs/{job_id}/retry")
def retry_job(job_id: int):
    job = video_worker.retry_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.patch("/api/production/jobs/{job_id}")
def update_job(job_id: int, patch: JobPatch):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM video_jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")
        updates, params = [], []
        if patch.title is not None:
            updates.append("title = ?")
            params.append(patch.title)
        if patch.caption is not None:
            updates.append("caption = ?")
            params.append(patch.caption)
        if patch.hashtags is not None:
            updates.append("hashtags = ?")
            params.append(patch.hashtags)
        if patch.approved is not None:
            updates.append("approved = ?")
            params.append(1 if patch.approved else 0)
        if updates:
            updates.append("updated_at = datetime('now')")
            params.append(job_id)
            conn.execute(f"UPDATE video_jobs SET {', '.join(updates)} WHERE id = ?", params)
    return video_worker.get_job(job_id)


@app.post("/api/production/approve-all")
def approve_all_jobs(when: Optional[str] = None, account_id: Optional[int] = None):
    target_date = when or date.today().isoformat()
    with get_db() as conn:
        if account_id is not None:
            conn.execute(
                "UPDATE video_jobs SET approved = 1, updated_at = datetime('now') WHERE date = ? AND account_id = ? AND status = 'completed'",
                (target_date, account_id),
            )
        else:
            conn.execute("UPDATE video_jobs SET approved = 1, updated_at = datetime('now') WHERE date = ? AND status = 'completed'", (target_date,))
    return {"ok": True, "jobs": video_worker.list_jobs(target_date, account_id=account_id)}


@app.delete("/api/production/jobs/{job_id}")
def delete_job(job_id: int):
    with get_db() as conn:
        conn.execute("UPDATE platform_variants SET video_job_id = NULL, approved = 0 WHERE video_job_id = ?", (job_id,))
        conn.execute("DELETE FROM prediction_feedback WHERE job_id = ?", (job_id,))
        conn.execute("DELETE FROM scheduled_posts WHERE job_id = ?", (job_id,))
        conn.execute("DELETE FROM reel_tracker_entries WHERE source_ref_key = ?", (f"job:{job_id}",))
        conn.execute("DELETE FROM video_jobs WHERE id = ?", (job_id,))
    return {"ok": True}


@app.get("/api/media/{when}/{filename}")
def serve_media(when: str, filename: str, download: bool = False):
    file_path = (WORKSPACE_ROOT / "days" / when / "2-final" / filename).resolve()
    if not file_path.exists() or WORKSPACE_ROOT not in file_path.parents:
        raise HTTPException(status_code=404, detail="Media file not found")
    media_type = "video/mp4" if filename.endswith(".mp4") else "image/jpeg"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'} if download else {}
    return FileResponse(file_path, media_type=media_type, headers=headers)


class InstagramConnectRequest(BaseModel):
    access_token: str


class SchedulePostRequest(BaseModel):
    job_id: int
    ig_account_id: int
    scheduled_at: str


@app.get("/api/overview")
def get_overview(when: Optional[str] = None, account_id: Optional[int] = None):
    if account_id is not None:
        data = account_service.get_account_overview(account_id, when)
        data["sheet_url"] = sheets_service.get_sheet_url()
        return data
    target_date = when or date.today().isoformat()
    month_prefix = target_date[:7]
    with get_db() as conn:
        topics_total = conn.execute("SELECT COUNT(*) AS c FROM daily_topics WHERE date = ?", (target_date,)).fetchone()["c"]
        topics_selected = conn.execute("SELECT COUNT(*) AS c FROM daily_topics WHERE date = ? AND status IN ('selected', 'approved')", (target_date,)).fetchone()["c"]
        jobs_generating = conn.execute("SELECT COUNT(*) AS c FROM video_jobs WHERE date = ? AND status IN ('queued','researching','downloading','transcribing','editing','rendering')", (target_date,)).fetchone()["c"]
        jobs_completed = conn.execute("SELECT COUNT(*) AS c FROM video_jobs WHERE date = ? AND status = 'completed'", (target_date,)).fetchone()["c"]
        jobs_awaiting_approval = conn.execute("SELECT COUNT(*) AS c FROM video_jobs WHERE date = ? AND status = 'completed' AND approved = 0", (target_date,)).fetchone()["c"]
        jobs_failed = conn.execute("SELECT COUNT(*) AS c FROM video_jobs WHERE date = ? AND status = 'failed'", (target_date,)).fetchone()["c"]
        ig_scheduled = conn.execute("SELECT COUNT(*) AS c FROM scheduled_posts WHERE status = 'scheduled'").fetchone()["c"]
        ig_published = conn.execute("SELECT COUNT(*) AS c FROM scheduled_posts WHERE status = 'published'").fetchone()["c"]
        month_total = conn.execute("SELECT COUNT(*) AS c FROM video_jobs WHERE date LIKE ? AND status = 'completed'", (f"{month_prefix}%",)).fetchone()["c"]
    return {
        "date": target_date,
        "topics_total": topics_total,
        "topics_selected": topics_selected,
        "jobs_generating": jobs_generating,
        "jobs_completed": jobs_completed,
        "jobs_awaiting_approval": jobs_awaiting_approval,
        "jobs_failed": jobs_failed,
        "ig_scheduled": ig_scheduled,
        "ig_published": ig_published,
        "month_total": month_total,
        "sheet_url": sheets_service.get_sheet_url(),
    }


@app.post("/api/instagram/connect")
def connect_instagram(req: InstagramConnectRequest):
    try:
        accounts = instagram_service.connect_account_with_token(req.access_token)
        return {"ok": True, "connected": accounts, "accounts": instagram_service.list_accounts()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/instagram/accounts")
def get_instagram_accounts():
    return {"accounts": instagram_service.list_accounts()}


@app.post("/api/instagram/schedule")
def schedule_instagram_post(req: SchedulePostRequest):
    try:
        return instagram_service.create_scheduled_post(req.job_id, req.ig_account_id, req.scheduled_at)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/instagram/posts")
def list_instagram_posts(account_id: Optional[int] = None):
    return {"posts": instagram_service.list_scheduled_posts(account_id=account_id)}


@app.post("/api/sheets/sync/{post_id}")
def sync_post_to_sheet(post_id: int):
    return sheets_service.sync_post(post_id)


@app.get("/api/sheets/info")
def sheet_info():
    return {"sheet_url": sheets_service.get_sheet_url()}


class CompetitorPageRequest(BaseModel):
    profile_url: str
    category: str = "Hip-Hop Media"
    notes: str = ""
    followers_count: Optional[int] = None
    account_id: Optional[int] = None


@app.get("/api/intelligence/summary")
def intelligence_summary(account_id: Optional[int] = None):
    return intelligence_service.get_intelligence_summary(account_id=account_id)


@app.get("/api/intelligence/competitors")
def list_competitors(account_id: Optional[int] = None):
    return {"pages": intelligence_service.list_competitor_pages(account_id=account_id)}


@app.post("/api/intelligence/competitors")
def add_competitor(req: CompetitorPageRequest):
    try:
        pages = intelligence_service.add_competitor_page(
            req.profile_url, req.category, req.notes, req.followers_count, account_id=req.account_id
        )
        return {"ok": True, "pages": pages}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/intelligence/competitors/{page_id}")
def remove_competitor(page_id: int):
    return intelligence_service.delete_competitor_page(page_id)


@app.get("/api/intelligence/reels")
def list_analyzed_reels(account_id: Optional[int] = None):
    return {"reels": intelligence_service.list_reel_analyses(account_id=account_id)}


@app.post("/api/intelligence/analyze-reel")
async def analyze_reel_endpoint(
    reel_url: str = Form(...),
    account_name: str = Form(""),
    topic: str = Form(""),
    artists: str = Form(""),
    views: Optional[int] = Form(None),
    likes: Optional[int] = Form(None),
    comments: Optional[int] = Form(None),
    shares: Optional[int] = Form(None),
    duration_sec: Optional[float] = Form(None),
    caption_text: str = Form(""),
    account_id: Optional[int] = Form(None),
    video_file: Optional[UploadFile] = File(None),
):
    local_path = None
    if video_file and video_file.filename:
        uploads_dir = WORKSPACE_ROOT / "share" / "analyzed_reels"
        uploads_dir.mkdir(parents=True, exist_ok=True)
        local_path = uploads_dir / Path(video_file.filename).name
        local_path.write_bytes(await video_file.read())
    artist_list = [a.strip() for a in artists.split(",") if a.strip()]
    result = intelligence_service.analyze_reel(
        reel_url=reel_url, account_name=account_name, topic=topic, featured_artists=artist_list,
        views=views, likes=likes, comments=comments, shares=shares, duration_sec=duration_sec,
        caption_text=caption_text, local_mp4_path=local_path, account_id=account_id,
    )
    return result


@app.get("/api/intelligence/hiffi-insights")
def get_hiffi_insights(account_id: Optional[int] = None):
    return intelligence_service.get_hiffi_insights_summary(account_id=account_id)


@app.post("/api/intelligence/sync-hiffi-insights")
def sync_hiffi_insights(account_id: Optional[int] = None):
    try:
        return intelligence_service.sync_hiffi_insights(account_id=account_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class MultiPlatformGenerateRequest(BaseModel):
    topic_id: int
    platforms: list[str] = []
    auto_best: bool = False


class MultiPlatformBatchRequest(BaseModel):
    date: Optional[str] = None
    account_id: Optional[int] = None
    topic_ids: list[int] = []
    platforms: list[str] = []
    auto_best: bool = False


class AddVariantRequest(BaseModel):
    platform: str


class VariantPatch(BaseModel):
    hook: Optional[str] = None
    title: Optional[str] = None
    caption: Optional[str] = None
    hashtags: Optional[str] = None
    approved: Optional[bool] = None
    scheduled_at: Optional[str] = None
    publishing_status: Optional[str] = None


@app.get("/api/multiplatform/profiles")
def get_platform_profiles():
    return {"profiles": PLATFORM_PROFILES}


@app.get("/api/multiplatform/variants")
def list_multiplatform(when: Optional[str] = None, account_id: Optional[int] = None):
    return {"items": platform_engine.list_central_with_variants(when, account_id=account_id)}


@app.post("/api/multiplatform/generate")
def generate_multiplatform(req: MultiPlatformGenerateRequest):
    try:
        items = platform_engine.generate_for_topic(req.topic_id, req.platforms, auto_best=req.auto_best)
        return {"ok": True, "items": items}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/multiplatform/generate-approved")
def generate_multiplatform_batch(req: MultiPlatformBatchRequest):
    try:
        items = platform_engine.generate_for_approved_topics(
            when=req.date,
            account_id=req.account_id,
            topic_ids=req.topic_ids or None,
            platforms=req.platforms or None,
            auto_best=req.auto_best,
        )
        return {"ok": True, "items": items}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/multiplatform/central/{central_id}/add-variant")
def add_mp_variant(central_id: int, req: AddVariantRequest):
    try:
        items = platform_engine.add_platform_variant(central_id, req.platform)
        return {"ok": True, "items": items}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/multiplatform/variants/{variant_id}")
def patch_variant(variant_id: int, patch: VariantPatch):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM platform_variants WHERE id = ?", (variant_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Variant not found")
        updates, params = ["updated_at = datetime('now')"], []
        for field in ("hook", "title", "caption", "hashtags", "scheduled_at", "publishing_status"):
            val = getattr(patch, field)
            if val is not None:
                updates.append(f"{field} = ?")
                params.append(val)
        if patch.approved is not None:
            updates.append("approved = ?")
            params.append(1 if patch.approved else 0)
        params.append(variant_id)
        conn.execute(f"UPDATE platform_variants SET {', '.join(updates)} WHERE id = ?", params)

    if patch.approved:
        platform_engine.promote_variant_to_library(variant_id)
    else:
        platform_engine.sync_variant_job(variant_id)

    with get_db() as conn:
        updated = dict(conn.execute("SELECT * FROM platform_variants WHERE id = ?", (variant_id,)).fetchone())
    return updated


@app.post("/api/multiplatform/central/{central_id}/approve-all")
def approve_all_central(central_id: int):
    try:
        items = platform_engine.approve_all_central_variants(central_id)
        return {"ok": True, "items": items}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/multiplatform/variants/{variant_id}/regenerate")
def regenerate_mp_variant(variant_id: int):
    return platform_engine.regenerate_variant(variant_id)


@app.delete("/api/multiplatform/variants/{variant_id}")
def delete_mp_variant(variant_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM platform_performance WHERE variant_id = ?", (variant_id,))
        conn.execute("DELETE FROM reel_tracker_entries WHERE source_ref_key = ?", (f"variant:{variant_id}",))
        conn.execute("DELETE FROM platform_variants WHERE id = ?", (variant_id,))
    return {"ok": True}


class ReelTrackerCreate(BaseModel):
    account_id: Optional[int] = None
    date: str = ""
    platform: str = "instagram"
    title: str
    caption: str = ""
    original_link: str = ""
    uploaded_link: str = ""
    status: str = "uploaded"


class ReelTrackerPatch(BaseModel):
    date: Optional[str] = None
    platform: Optional[str] = None
    title: Optional[str] = None
    caption: Optional[str] = None
    original_link: Optional[str] = None
    uploaded_link: Optional[str] = None
    status: Optional[str] = None


@app.get("/api/reels-tracker")
def list_reels_tracker(account_id: Optional[int] = None):
    return reel_tracker_service.list_entries(account_id=account_id)


@app.post("/api/reels-tracker")
def add_reel_tracker_entry(req: ReelTrackerCreate):
    return reel_tracker_service.add_manual_entry(
        account_id=req.account_id,
        entry_date=req.date,
        platform=req.platform,
        title=req.title,
        caption=req.caption,
        original_link=req.original_link,
        uploaded_link=req.uploaded_link,
        status=req.status,
    )


@app.patch("/api/reels-tracker/{entry_id}")
def update_reel_tracker_entry(entry_id: int, patch: ReelTrackerPatch):
    updated = reel_tracker_service.update_entry(entry_id, **patch.model_dump())
    if not updated:
        raise HTTPException(status_code=404, detail="Entry not found")
    return updated


@app.delete("/api/reels-tracker/{entry_id}")
def delete_reel_tracker_entry(entry_id: int):
    return reel_tracker_service.delete_entry(entry_id)


@app.get("/api/media/raw/{rel_path:path}")
def serve_raw_media(rel_path: str, download: bool = False):
    file_path = (WORKSPACE_ROOT / rel_path).resolve()
    if not file_path.exists() or WORKSPACE_ROOT not in file_path.parents:
        raise HTTPException(status_code=404, detail="File not found")
    media_type = "video/mp4" if file_path.suffix == ".mp4" else "image/jpeg"
    headers = {"Content-Disposition": f'attachment; filename="{file_path.name}"'} if download else {}
    return FileResponse(file_path, media_type=media_type, headers=headers)
