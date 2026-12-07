"""Background video production worker wrapping existing Hiffi Python scripts."""
import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import hiffi_bridge as bridge
import script_agent
from db import get_db

EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hiffi-worker")
PATH_ENV = f"/opt/homebrew/bin:/usr/local/bin:{os.environ.get('PATH', '')}"


def _update_job(job_id, **fields):
    fields["updated_at"] = "datetime('now')"
    sets = []
    params = []
    for k, v in fields.items():
        if k == "updated_at":
            sets.append("updated_at = datetime('now')")
        else:
            sets.append(f"{k} = ?")
            params.append(v)
    params.append(job_id)
    with get_db() as conn:
        conn.execute(f"UPDATE video_jobs SET {', '.join(sets)} WHERE id = ?", params)


def _run_cmd(cmd, cwd=None, extra_env=None):
    env = {**os.environ, "PATH": PATH_ENV, "HIFFI_HOME": str(bridge.WORKSPACE_ROOT), "HF_HUB_DISABLE_XET": "1"}
    if extra_env:
        env.update(extra_env)
    res = subprocess.run(cmd, cwd=str(cwd or bridge.WORKSPACE_ROOT), env=env, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout or f"Command failed: {' '.join(cmd)}")[-1200:])
    return res.stdout


def _probe_duration(mp4_path):
    out = _run_cmd(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(mp4_path)])
    return round(float(out.strip() or 0), 2)


def _make_thumbnail(mp4_path, thumb_path):
    _run_cmd(["ffmpeg", "-y", "-loglevel", "error", "-ss", "3", "-i", str(mp4_path), "-frames:v", "1", "-vf", "scale=540:-1", str(thumb_path)])


def _default_copy(title, summary, artists, source_credit):
    artist_tags = " ".join(f"#{re.sub(r'[^A-Za-z0-9]', '', a)}" for a in artists[:4] if a)
    hashtags = f"{artist_tags} #HipHopNews #HipHop #RapNews #Hiffi".strip()
    caption = f"{title} — {summary} Thoughts? 👇"
    if source_credit:
        caption += f"\n\nSource: {source_credit}"
    return caption, hashtags


def _pick_moment_from_transcript(transcript_text, start_hint=60.0):
    lines = [l for l in transcript_text.splitlines() if l.startswith("[")]
    if not lines:
        return start_hint, start_hint + 36.0
    for l in lines:
        m = re.match(r"\[(\d+)s\s", l)
        if m and int(m.group(1)) >= 45:
            s = float(m.group(1))
            return s, s + 36.0
    return 15.0, 51.0


def _account_out_path(job: dict, default_path: Path) -> Path:
    """Keep official_hiphop at 2-final/NN-slug.mp4 and isolate other accounts in 2-final/<slug>/."""
    import account_service

    acc = account_service.get_account(job.get("account_id") or 1)
    if not acc or acc["slug"] == "official_hiphop":
        return default_path
    acc_dir = default_path.parent / acc["slug"]
    acc_dir.mkdir(parents=True, exist_ok=True)
    return acc_dir / default_path.name


def _process_clip(job, topic):
    when = job["date"]
    url = job["source_video_url"]
    if not url:
        raise RuntimeError("No source_video_url provided for Podcast Clip")

    _update_job(job["id"], status="transcribing", stage_detail="Fetching transcript & researching best 30-40s moment", progress_pct=35)
    t_out = _run_cmd([str(bridge.VENV_PYTHON), str(bridge.SCRIPTS_DIR / "transcript.py"), url, "--from", "0", "--to", "360", "--date", when])
    artists = json.loads(topic["artists_json"]) if topic else []
    pick = script_agent.pick_clip_moment(t_out, job["title"], artists)
    start_s, end_s = float(pick["start_sec"]), float(pick["end_sec"])
    hook = pick.get("hook") or job["title"]

    default_mp4 = bridge.hiffi.post_paths(job["post_number"], job["slug"], when)["final"]
    out_mp4 = _account_out_path(job, default_mp4)
    _update_job(job["id"], status="editing", stage_detail=f"Reframing & captioning ({start_s:.0f}s–{end_s:.0f}s)", progress_pct=65, start_sec=start_s, end_sec=end_s, caption=pick.get("caption", ""), hashtags=pick.get("hashtags", ""))
    _run_cmd([
        str(bridge.VENV_PYTHON), str(bridge.SCRIPTS_DIR / "make_clip.py"), url,
        "--start", str(start_s), "--end", str(end_s),
        "--hook", hook, "--post", str(job["post_number"]), "--slug", job["slug"],
        "--date", when, "--layout", "track", "--out", str(out_mp4),
    ])
    return out_mp4, start_s, end_s


def _process_recap(job, topic):
    when = job["date"]
    _update_job(job["id"], status="researching", stage_detail="Researching sources, writing script & fetching images", progress_pct=20)
    post_info = bridge.hiffi.post_paths(job["post_number"], job["slug"], when)
    project_dir = post_info["project"]
    (project_dir / "source").mkdir(parents=True, exist_ok=True)
    (project_dir / "inputs").mkdir(parents=True, exist_ok=True)

    script_text, spec, cap, tags = script_agent.write_recap_package(topic or {"title": job["title"], "summary": ""}, project_dir)
    if cap or tags:
        _update_job(job["id"], caption=cap, hashtags=tags)
    (project_dir / "source" / "script.json").write_text(json.dumps({"text": script_text}, indent=2))
    (project_dir / "source" / "spec.json").write_text(json.dumps(spec, indent=2))

    _update_job(job["id"], status="transcribing", stage_detail="Generating warm gossip voiceover", progress_pct=45)
    _run_cmd([str(bridge.VENV_PYTHON), str(bridge.SKILL_DIR / "templates/recap/tts_turbo.py"), str(project_dir), "--takes", "3"])

    _update_job(job["id"], status="editing", stage_detail="Building HyperFrames timeline", progress_pct=65)
    _run_cmd([str(bridge.VENV_PYTHON), str(bridge.SKILL_DIR / "templates/recap/build.py"), str(project_dir)])

    _update_job(job["id"], status="rendering", stage_detail="Rendering HyperFrames & normalizing audio", progress_pct=85)
    folders = bridge.get_day_folders(when)
    raw_mp4 = folders["work"] / f"{job['post_number']:02d}-{job['slug']}-raw.mp4"
    out_mp4 = _account_out_path(job, post_info["final"])
    _run_cmd(["npx", "--yes", "hyperframes@0.9.11", "render", "-o", str(raw_mp4)], cwd=project_dir)
    _run_cmd([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(raw_mp4),
        "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart", str(out_mp4),
    ])
    return out_mp4, 0.0, 0.0


def run_job(job_id: int):
    """Execute a single video generation job end-to-end."""
    with get_db() as conn:
        job = conn.execute("SELECT * FROM video_jobs WHERE id = ?", (job_id,)).fetchone()
        if not job:
            return
        job = dict(job)
        topic = conn.execute("SELECT * FROM daily_topics WHERE id = ?", (job["topic_id"],)).fetchone() if job["topic_id"] else None
        topic = dict(topic) if topic else None

    try:
        _update_job(job_id, status="researching", stage_detail="Preparing workspace & sources", progress_pct=15, error_message="")
        if job["format"] == "clip" and job["source_video_url"]:
            out_mp4, start_s, end_s = _process_clip(job, topic)
        else:
            out_mp4, start_s, end_s = _process_recap(job, topic)

        _update_job(job_id, status="rendering", stage_detail="Extracting thumbnail & finalizing", progress_pct=92)
        thumb_path = out_mp4.with_name(f"{out_mp4.stem}-thumb.jpg")
        _make_thumbnail(out_mp4, thumb_path)
        duration = _probe_duration(out_mp4)
        min_expected = 18.0 if job["format"] == "clip" else 14.0
        if not out_mp4.exists() or out_mp4.stat().st_size < 50_000 or duration < min_expected:
            raise RuntimeError(f"Output video incomplete ({duration:.2f}s < {min_expected:.0f}s)")

        artists = json.loads(topic["artists_json"]) if topic else []
        summary = topic["summary"] if topic else ""
        source_credit = "Podcast Clip" if job["format"] == "clip" else "Hiffi"
        fresh = get_job(job_id) or {}
        caption = fresh.get("caption") or ""
        hashtags = fresh.get("hashtags") or ""
        if not caption:
            caption, hashtags = _default_copy(job["title"], summary, artists, source_credit if job["format"] == "clip" else "")

        rel_mp4 = str(out_mp4.relative_to(bridge.WORKSPACE_ROOT))
        rel_thumb = str(thumb_path.relative_to(bridge.WORKSPACE_ROOT))

        # Record in history.jsonl
        cmd = [
            str(bridge.VENV_PYTHON), str(bridge.SCRIPTS_DIR / "history.py"), "add",
            "--format", job["format"], "--story", job["slug"], "--title", job["title"],
            "--artists", ",".join(artists), "--file", rel_mp4,
        ]
        if job["source_video_url"]:
            cmd += ["--video", job["source_video_url"], "--start", str(start_s), "--end", str(end_s)]
        try:
            _run_cmd(cmd)
        except Exception:
            pass

        _update_job(
            job_id, status="completed", stage_detail="Ready for review", progress_pct=100,
            output_file=rel_mp4, thumbnail_file=rel_thumb, duration_sec=duration,
            caption=caption, hashtags=hashtags, source_credit=source_credit,
        )
    except Exception as exc:
        _update_job(job_id, status="failed", stage_detail="Generation failed", error_message=str(exc))


def enqueue_approved_topics(when=None, account_id=None):
    """Create video_jobs for all approved topics on a date (optionally scoped to an account) and submit to worker."""
    when = when or date.today().isoformat()
    with get_db() as conn:
        if account_id is not None:
            topics = conn.execute(
                "SELECT * FROM daily_topics WHERE date = ? AND account_id = ? AND status = 'approved' ORDER BY rank ASC",
                (when, account_id),
            ).fetchall()
        else:
            topics = conn.execute("SELECT * FROM daily_topics WHERE date = ? AND status = 'approved' ORDER BY rank ASC", (when,)).fetchall()
        if not topics:
            return []
        max_num_row = conn.execute("SELECT COALESCE(MAX(post_number), 0) AS m FROM video_jobs WHERE date = ?", (when,)).fetchone()
        next_num = int(max_num_row["m"]) + 1
        job_ids = []
        for offset, t in enumerate(topics):
            fmt_map = {"Podcast Clip": "clip", "News Recap": "recap", "Countdown": "countdown", "Deep Dive": "deep-dive"}
            fmt = fmt_map.get(t["suggested_format"], "clip" if t["source_video_url"] else "recap")
            post_num = next_num + offset
            slug = bridge.hiffi.slugify(t["title"])
            t_acc_id = t["account_id"] or 1
            cur = conn.execute(
                """INSERT INTO video_jobs (date, account_id, post_number, slug, topic_id, title, format, source_video_url, status, stage_detail, progress_pct)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'queued', 'Waiting in queue', 0)""",
                (when, t_acc_id, post_num, slug, t["id"], t["title"], fmt, t["source_video_url"] or ""),
            )
            job_ids.append(cur.lastrowid)
    for jid in job_ids:
        EXECUTOR.submit(run_job, jid)
    return list_jobs(when, account_id=account_id)


def enqueue_single_topic(topic_id: int):
    """Approve and queue a single topic immediately for video generation."""
    with get_db() as conn:
        t = conn.execute("SELECT * FROM daily_topics WHERE id = ?", (topic_id,)).fetchone()
        if not t:
            return None
        when = t["date"]
        t_acc_id = t["account_id"] or 1
        conn.execute("UPDATE daily_topics SET status = 'approved' WHERE id = ?", (topic_id,))
        conn.execute("UPDATE global_topic_allocations SET status = 'approved' WHERE topic_id = ?", (topic_id,))
        max_num_row = conn.execute("SELECT COALESCE(MAX(post_number), 0) AS m FROM video_jobs WHERE date = ?", (when,)).fetchone()
        post_num = int(max_num_row["m"]) + 1
        fmt_map = {"Podcast Clip": "clip", "News Recap": "recap", "Countdown": "countdown", "Deep Dive": "deep-dive"}
        fmt = fmt_map.get(t["suggested_format"], "clip" if t["source_video_url"] else "recap")
        slug = bridge.hiffi.slugify(t["title"])
        cur = conn.execute(
            """INSERT INTO video_jobs (date, account_id, post_number, slug, topic_id, title, format, source_video_url, status, stage_detail, progress_pct)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'queued', 'Waiting in queue', 0)""",
            (when, t_acc_id, post_num, slug, t["id"], t["title"], fmt, t["source_video_url"] or ""),
        )
        jid = cur.lastrowid
    EXECUTOR.submit(run_job, jid)
    return get_job(jid)


def retry_job(job_id: int):
    """Reset a job and re-submit it to the worker."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM video_jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            return None
        clean_slug = bridge.hiffi.slugify(row["title"])
        conn.execute(
            "UPDATE video_jobs SET slug=?, status='queued', stage_detail='Re-queued', progress_pct=0, error_message='', retry_count=retry_count+1, updated_at=datetime('now') WHERE id=?",
            (clean_slug, job_id),
        )
    EXECUTOR.submit(run_job, job_id)
    return get_job(job_id)


def list_jobs(when=None, account_id=None):
    """Return all video_jobs (optionally filtered by date and/or account_id)."""
    with get_db() as conn:
        clauses, params = [], []
        if when:
            clauses.append("date = ?")
            params.append(when)
        if account_id is not None:
            clauses.append("account_id = ?")
            params.append(account_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order = "ORDER BY post_number ASC" if when else "ORDER BY date DESC, post_number ASC"
        rows = conn.execute(f"SELECT * FROM video_jobs {where} {order}", params).fetchall()
    return [dict(r) for r in rows]


def get_job(job_id: int):
    """Return a single video_job dict."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM video_jobs WHERE id = ?", (job_id,)).fetchone()
    return dict(row) if row else None
