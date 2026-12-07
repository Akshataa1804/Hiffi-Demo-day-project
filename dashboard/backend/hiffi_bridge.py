"""Bridge to existing Hiffi CLI scripts, settings.toml, and history.jsonl."""
import os
import subprocess
import sys
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = WORKSPACE_ROOT / "hiphop-clips-skill"
SCRIPTS_DIR = SKILL_DIR / "scripts"
VENV_PYTHON = SKILL_DIR / ".venv311" / "bin" / "python"

os.environ.setdefault("HIFFI_HOME", str(WORKSPACE_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import hiffi  # noqa: E402
import history  # noqa: E402


def get_settings():
    """Return merged settings.toml dictionary."""
    return hiffi.settings()


def get_day_folders(when=None):
    """Ensure and return day folder paths for YYYY-MM-DD."""
    return hiffi.day(when, create=True)


def get_history(days=30):
    """Return recent history.jsonl entries."""
    entries = history.load()
    return entries[-200:] if days is None else entries


def check_duplicate(format_name, title, artists, story="", video_url="", start=0.0, end=0.0):
    """Check candidate against history.jsonl using existing history.find_conflicts."""
    from datetime import date
    cand = {
        "title": title,
        "story": history.slug(story or title),
        "format": format_name,
        "artists": artists,
        "video_id": history.video_id(video_url) if video_url else None,
        "start": start,
        "end": end,
    }
    blocks, warnings = history.find_conflicts(history.load(), cand, date.today())
    return blocks, warnings


def run_find_videos(when=None):
    """Run existing find_videos.py script for the given date."""
    cmd = [str(VENV_PYTHON), str(SCRIPTS_DIR / "find_videos.py")]
    if when:
        cmd += ["--date", when]
    env = {**os.environ, "HIFFI_HOME": str(WORKSPACE_ROOT)}
    res = subprocess.run(cmd, cwd=str(WORKSPACE_ROOT), env=env, capture_output=True, text=True, check=True)
    return res.stdout
