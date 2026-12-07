"""SQLite database initialization and helpers for the Hiffi dashboard."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = WORKSPACE_ROOT / "hiffi_dashboard.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    rank INTEGER NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    artists_json TEXT NOT NULL DEFAULT '[]',
    source_links_json TEXT NOT NULL DEFAULT '[]',
    why_trending TEXT NOT NULL DEFAULT '',
    relevance_score INTEGER NOT NULL DEFAULT 75,
    trending_potential TEXT NOT NULL DEFAULT 'Medium',
    suggested_format TEXT NOT NULL DEFAULT 'Podcast Clip',
    source_video_url TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'candidate',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS video_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    post_number INTEGER NOT NULL,
    slug TEXT NOT NULL,
    topic_id INTEGER REFERENCES daily_topics(id),
    title TEXT NOT NULL,
    format TEXT NOT NULL DEFAULT 'clip',
    source_video_url TEXT DEFAULT '',
    start_sec REAL DEFAULT 0,
    end_sec REAL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'queued',
    stage_detail TEXT NOT NULL DEFAULT '',
    progress_pct INTEGER NOT NULL DEFAULT 0,
    output_file TEXT DEFAULT '',
    thumbnail_file TEXT DEFAULT '',
    duration_sec REAL DEFAULT 0,
    caption TEXT DEFAULT '',
    hashtags TEXT DEFAULT '',
    source_credit TEXT DEFAULT '',
    approved INTEGER NOT NULL DEFAULT 0,
    error_message TEXT DEFAULT '',
    retry_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS instagram_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ig_user_id TEXT NOT NULL UNIQUE,
    username TEXT NOT NULL,
    page_id TEXT DEFAULT '',
    access_token TEXT NOT NULL,
    token_expires_at TEXT DEFAULT '',
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS scheduled_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL REFERENCES video_jobs(id),
    ig_account_id INTEGER NOT NULL REFERENCES instagram_accounts(id),
    scheduled_at TEXT NOT NULL,
    container_id TEXT DEFAULT '',
    ig_media_id TEXT DEFAULT '',
    ig_permalink TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'scheduled',
    published_at TEXT DEFAULT '',
    error_message TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sheet_sync (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scheduled_post_id INTEGER NOT NULL UNIQUE REFERENCES scheduled_posts(id),
    sheet_row_number INTEGER NOT NULL,
    last_synced_at TEXT NOT NULL DEFAULT (datetime('now')),
    status TEXT NOT NULL DEFAULT 'synced'
);

CREATE TABLE IF NOT EXISTS competitor_pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    profile_url TEXT NOT NULL,
    display_name TEXT DEFAULT '',
    category TEXT NOT NULL DEFAULT 'Hip-Hop Media',
    followers_count INTEGER DEFAULT NULL,
    metrics_source TEXT NOT NULL DEFAULT 'user_provided',
    top_formats_json TEXT NOT NULL DEFAULT '[]',
    frequent_artists_json TEXT NOT NULL DEFAULT '[]',
    common_topics_json TEXT NOT NULL DEFAULT '[]',
    editing_style TEXT DEFAULT '',
    caption_patterns TEXT DEFAULT '',
    posting_frequency TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    last_analyzed_at TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS reel_analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reel_url TEXT NOT NULL,
    account_name TEXT DEFAULT '',
    featured_artists_json TEXT NOT NULL DEFAULT '[]',
    topic TEXT DEFAULT '',
    views INTEGER DEFAULT NULL,
    likes INTEGER DEFAULT NULL,
    comments INTEGER DEFAULT NULL,
    shares INTEGER DEFAULT NULL,
    posted_at TEXT DEFAULT '',
    duration_sec REAL DEFAULT NULL,
    engagement_rate REAL DEFAULT NULL,
    metrics_source TEXT NOT NULL DEFAULT 'user_provided',
    transcript TEXT DEFAULT '',
    hook TEXT DEFAULT '',
    retention_mechanism TEXT DEFAULT '',
    storytelling_structure TEXT DEFAULT '',
    reaction_moment TEXT DEFAULT '',
    editing_techniques TEXT DEFAULT '',
    captions_style TEXT DEFAULT '',
    broll_style TEXT DEFAULT '',
    share_comment_triggers TEXT DEFAULT '',
    why_performed TEXT DEFAULT '',
    local_video_path TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS hiffi_insights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ig_media_id TEXT NOT NULL UNIQUE,
    permalink TEXT DEFAULT '',
    caption TEXT DEFAULT '',
    media_type TEXT DEFAULT 'REELS',
    timestamp TEXT DEFAULT '',
    views INTEGER DEFAULT 0,
    reach INTEGER DEFAULT 0,
    likes INTEGER DEFAULT 0,
    comments INTEGER DEFAULT 0,
    shares INTEGER DEFAULT 0,
    saved INTEGER DEFAULT 0,
    engagement_rate REAL DEFAULT 0.0,
    duration_sec REAL DEFAULT 0.0,
    topic TEXT DEFAULT '',
    featured_artist TEXT DEFAULT '',
    editing_format TEXT DEFAULT '',
    performance_tier TEXT DEFAULT 'average',
    snapshot_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS prediction_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER REFERENCES daily_topics(id),
    job_id INTEGER REFERENCES video_jobs(id),
    scheduled_post_id INTEGER REFERENCES scheduled_posts(id),
    predicted_score INTEGER DEFAULT 0,
    actual_views INTEGER DEFAULT 0,
    actual_engagement_rate REAL DEFAULT 0.0,
    hiffi_avg_views INTEGER DEFAULT 0,
    performance_delta REAL DEFAULT 0.0,
    notes TEXT DEFAULT '',
    evaluated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS central_content (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    topic_id INTEGER REFERENCES daily_topics(id),
    title TEXT NOT NULL,
    summary TEXT DEFAULT '',
    artists_json TEXT NOT NULL DEFAULT '[]',
    source_video_url TEXT DEFAULT '',
    transcript TEXT DEFAULT '',
    key_statements_json TEXT NOT NULL DEFAULT '[]',
    fact_notes TEXT DEFAULT '',
    source_attribution TEXT DEFAULT '',
    recommended_platforms_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS platform_variants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    central_id INTEGER NOT NULL REFERENCES central_content(id),
    platform TEXT NOT NULL,
    format_type TEXT NOT NULL DEFAULT 'clip',
    suitability_score INTEGER NOT NULL DEFAULT 80,
    suitability_reason TEXT DEFAULT '',
    hook TEXT DEFAULT '',
    title TEXT DEFAULT '',
    caption TEXT DEFAULT '',
    hashtags TEXT DEFAULT '',
    seo_description TEXT DEFAULT '',
    start_sec REAL DEFAULT 0,
    end_sec REAL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'queued',
    stage_detail TEXT DEFAULT '',
    progress_pct INTEGER NOT NULL DEFAULT 0,
    output_file TEXT DEFAULT '',
    shared_master_from_id INTEGER DEFAULT NULL,
    approved INTEGER NOT NULL DEFAULT 0,
    publishing_status TEXT NOT NULL DEFAULT 'draft',
    scheduled_at TEXT DEFAULT '',
    external_post_id TEXT DEFAULT '',
    error_message TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS platform_performance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    variant_id INTEGER NOT NULL REFERENCES platform_variants(id),
    platform TEXT NOT NULL,
    views INTEGER DEFAULT 0,
    reach INTEGER DEFAULT 0,
    avg_watch_time_sec REAL DEFAULT 0.0,
    completion_rate REAL DEFAULT 0.0,
    likes INTEGER DEFAULT 0,
    comments INTEGER DEFAULT 0,
    shares INTEGER DEFAULT 0,
    saves INTEGER DEFAULT 0,
    reposts INTEGER DEFAULT 0,
    followers_gained INTEGER DEFAULT 0,
    recorded_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    handle TEXT DEFAULT '',
    description TEXT DEFAULT '',
    identity_summary TEXT DEFAULT '',
    training_source_type TEXT NOT NULL DEFAULT 'spreadsheet',
    strategy_profile_json TEXT NOT NULL DEFAULT '{}',
    research_prefs_json TEXT NOT NULL DEFAULT '{}',
    generation_settings_json TEXT NOT NULL DEFAULT '{}',
    ig_account_id INTEGER DEFAULT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS training_imports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type TEXT NOT NULL,
    filename TEXT NOT NULL,
    file_path TEXT DEFAULT '',
    file_hash TEXT NOT NULL,
    account_id INTEGER REFERENCES accounts(id),
    status TEXT NOT NULL DEFAULT 'completed',
    total_rows INTEGER NOT NULL DEFAULT 0,
    imported_rows INTEGER NOT NULL DEFAULT 0,
    skipped_duplicates INTEGER NOT NULL DEFAULT 0,
    flagged_rows INTEGER NOT NULL DEFAULT 0,
    ignored_rows INTEGER NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL DEFAULT '{}',
    error_message TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS account_historical_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    import_id INTEGER REFERENCES training_imports(id),
    account_id INTEGER REFERENCES accounts(id),
    row_fingerprint TEXT NOT NULL UNIQUE,
    sheet_name TEXT NOT NULL,
    row_number INTEGER NOT NULL,
    assignment_status TEXT NOT NULL DEFAULT 'assigned',
    assignment_reason TEXT DEFAULT '',
    detected_handles_json TEXT NOT NULL DEFAULT '[]',
    title TEXT NOT NULL DEFAULT '',
    purpose TEXT DEFAULT '',
    category TEXT DEFAULT '',
    artists_json TEXT NOT NULL DEFAULT '[]',
    yt_url TEXT DEFAULT '',
    ig_url TEXT DEFAULT '',
    tiktok_url TEXT DEFAULT '',
    x_url TEXT DEFAULT '',
    drive_url TEXT DEFAULT '',
    views_estimate INTEGER DEFAULT NULL,
    engagement_notes TEXT DEFAULT '',
    posted_date TEXT DEFAULT '',
    story_signature TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS account_reference_docs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(id),
    import_id INTEGER REFERENCES training_imports(id),
    filename TEXT NOT NULL,
    file_hash TEXT NOT NULL,
    raw_text TEXT NOT NULL DEFAULT '',
    extracted_profile_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS global_topic_allocations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cycle_date TEXT NOT NULL,
    account_id INTEGER NOT NULL REFERENCES accounts(id),
    topic_id INTEGER REFERENCES daily_topics(id),
    story_key TEXT NOT NULL,
    canonical_title TEXT NOT NULL,
    canonical_summary TEXT DEFAULT '',
    artists_json TEXT NOT NULL DEFAULT '[]',
    entities_json TEXT NOT NULL DEFAULT '[]',
    source_urls_json TEXT NOT NULL DEFAULT '[]',
    source_video_id TEXT DEFAULT '',
    semantic_tokens_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'recommended',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS account_daily_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cycle_date TEXT NOT NULL,
    account_id INTEGER NOT NULL REFERENCES accounts(id),
    status TEXT NOT NULL DEFAULT 'idle',
    progress_pct INTEGER NOT NULL DEFAULT 0,
    stage_detail TEXT DEFAULT '',
    generated_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(cycle_date, account_id)
);

CREATE TABLE IF NOT EXISTS reel_tracker_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL DEFAULT 1 REFERENCES accounts(id),
    date TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT 'instagram',
    title TEXT NOT NULL DEFAULT '',
    caption TEXT NOT NULL DEFAULT '',
    original_link TEXT DEFAULT '',
    uploaded_link TEXT DEFAULT '',
    output_file TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'uploaded',
    source_type TEXT NOT NULL DEFAULT 'manual',
    source_ref_key TEXT DEFAULT '',
    is_deleted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

DEFAULT_ACCOUNTS = [
    {
        "slug": "official_hiphop",
        "name": "Official_Hiphop",
        "handle": "@official_hiphopmusic",
        "description": "Mainstream US hip-hop culture, iconic interviews, behind-the-scenes stories, and breaking rapper news.",
        "identity_summary": "Flagship hip-hop culture & interview moments channel covering major artists, viral podcast claims, behind-the-music stories, and breaking headlines.",
        "training_source_type": "spreadsheet",
        "research_prefs": {
            "focus": "Mainstream US hip-hop news, major podcast interviews, behind-the-music moments, and viral culture debates",
            "preferred_categories": [
                "Podcast clips and interesting interview moments",
                "Hip-hop news and breaking developments",
                "Controversies, beefs and public disputes",
                "Rapper career stories and achievements",
            ],
            "topics_per_cycle": 5,
        },
        "generation_settings": {
            "default_format": "Podcast Clip",
            "clip_target_seconds": [30, 40],
            "tone": "Warm, direct, authoritative hip-hop culture storytelling",
            "outro_enabled": True,
        },
    },
    {
        "slug": "raphop_official",
        "name": "Raphop Official",
        "handle": "@raphop_official",
        "description": "Fast-moving rap reactions, throwback gems, viral studio/interview clips, and artist lifestyle moments.",
        "identity_summary": "High-energy rap reaction & culture hub highlighting standout studio moments, throwbacks, street/industry honesty, and trending artist updates.",
        "training_source_type": "spreadsheet",
        "research_prefs": {
            "focus": "Viral rap interview reactions, candid studio process moments, throwback stories, music drops, and lifestyle updates",
            "preferred_categories": [
                "Artist interviews and viral moments",
                "Music releases, albums and collaborations",
                "Rappers' personal lives, relationships and lifestyle",
                "Paparazzi sightings, celebrity appearances and public events",
            ],
            "topics_per_cycle": 5,
        },
        "generation_settings": {
            "default_format": "Podcast Clip",
            "clip_target_seconds": [28, 42],
            "tone": "Conversational, reaction-driven, punchy",
            "outro_enabled": True,
        },
    },
    {
        "slug": "atlanta_hiphop",
        "name": "Atlanta HipHop",
        "handle": "@atlanta_hiphop_",
        "description": "Atlanta-first rap scene, ATL OGs & rising underground, Georgia entertainment economy, festivals, and local news.",
        "identity_summary": "Dedicated Atlanta hip-hop & culture channel rooted in the ATL scene — from T.I., Gucci Mane, 21 Savage, Young Thug, Future, and Gunna to Concrete Boys, ONE Musicfest, 85 South Show, and ATL civic/industry developments.",
        "training_source_type": "document",
        "research_prefs": {
            "focus": "Atlanta hip-hop artists, ATL podcasts (Big Facts, 85 South Show, expediTIously), Georgia film/music industry shifts, ATL festivals, and Fulton County / ATL news",
            "preferred_categories": [
                "Hip-hop news and breaking developments",
                "Podcast clips and interesting interview moments",
                "Industry developments and business stories",
                "Rapper career stories and achievements",
            ],
            "topics_per_cycle": 5,
        },
        "generation_settings": {
            "default_format": "Podcast Clip",
            "clip_target_seconds": [30, 45],
            "tone": "Authentic ATL cultural insight, street-smart, locally grounded",
            "outro_enabled": True,
        },
    },
    {
        "slug": "hiphop_snippets",
        "name": "Hiphop Snippets",
        "handle": "@_hiphop_snippets",
        "description": "Sharp, rapid-fire rapper interview snippets, rising underground voices, hot takes, and viral soundbites.",
        "identity_summary": "Punchy clip-first snippet feed focused on rapid-fire rapper interviews, emerging artists, unfiltered hot takes, and short viral soundbites.",
        "training_source_type": "spreadsheet",
        "research_prefs": {
            "focus": "Short high-retention rapper interview snippets, emerging/underground artists, unfiltered hot takes, and street/internet controversies",
            "preferred_categories": [
                "Podcast clips and interesting interview moments",
                "Artist interviews and viral moments",
                "Controversies, beefs and public disputes",
                "Other relevant rapper-related stories",
            ],
            "topics_per_cycle": 5,
        },
        "generation_settings": {
            "default_format": "Podcast Clip",
            "clip_target_seconds": [22, 36],
            "tone": "Snappy, curiosity-hooked, direct soundbite",
            "outro_enabled": True,
        },
    },
]


def _add_column_if_missing(conn: sqlite3.Connection, table: str, col: str, col_def: str):
    existing_cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in existing_cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")


def _seed_default_accounts(conn: sqlite3.Connection):
    import json

    for acc in DEFAULT_ACCOUNTS:
        row = conn.execute("SELECT id FROM accounts WHERE slug = ?", (acc["slug"],)).fetchone()
        if not row:
            conn.execute(
                """INSERT INTO accounts
                   (slug, name, handle, description, identity_summary, training_source_type,
                    strategy_profile_json, research_prefs_json, generation_settings_json)
                   VALUES (?, ?, ?, ?, ?, ?, '{}', ?, ?)""",
                (
                    acc["slug"],
                    acc["name"],
                    acc["handle"],
                    acc["description"],
                    acc["identity_summary"],
                    acc["training_source_type"],
                    json.dumps(acc["research_prefs"]),
                    json.dumps(acc["generation_settings"]),
                ),
            )


def init_db():
    """Create database tables, seed default accounts, and run lightweight column migrations."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(SCHEMA)
        _seed_default_accounts(conn)

        official_row = conn.execute("SELECT id FROM accounts WHERE slug = 'official_hiphop'").fetchone()
        default_acc_id = official_row[0] if official_row else 1

        daily_topic_migrations = {
            "reason_recommended": "TEXT NOT NULL DEFAULT ''",
            "scoring_breakdown_json": "TEXT NOT NULL DEFAULT '{}'",
            "viral_reel_refs_json": "TEXT NOT NULL DEFAULT '[]'",
            "competitor_insight": "TEXT NOT NULL DEFAULT ''",
            "hiffi_perf_insight": "TEXT NOT NULL DEFAULT ''",
            "account_id": f"INTEGER NOT NULL DEFAULT {default_acc_id}",
            "category": "TEXT NOT NULL DEFAULT ''",
            "viral_score": "INTEGER NOT NULL DEFAULT 75",
            "reference_match_json": "TEXT NOT NULL DEFAULT '[]'",
            "dedup_status": "TEXT NOT NULL DEFAULT 'unique'",
            "story_key": "TEXT NOT NULL DEFAULT ''",
        }
        for col, col_def in daily_topic_migrations.items():
            _add_column_if_missing(conn, "daily_topics", col, col_def)

        _add_column_if_missing(conn, "platform_variants", "carousel_slides_json", "TEXT NOT NULL DEFAULT '[]'")
        _add_column_if_missing(conn, "platform_variants", "video_job_id", "INTEGER DEFAULT NULL")
        for table in (
            "video_jobs",
            "central_content",
            "competitor_pages",
            "reel_analyses",
            "hiffi_insights",
            "prediction_feedback",
            "scheduled_posts",
        ):
            _add_column_if_missing(conn, table, "account_id", f"INTEGER NOT NULL DEFAULT {default_acc_id}")

        conn.execute("CREATE INDEX IF NOT EXISTS idx_daily_topics_date_acc ON daily_topics(date, account_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_hist_posts_acc_status ON account_historical_posts(account_id, assignment_status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_global_alloc_date_acc ON global_topic_allocations(cycle_date, account_id)")


@contextmanager
def get_db():
    """Yield a sqlite3 connection with Row factory and auto-commit."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
