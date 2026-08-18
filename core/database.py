import sqlite3
from core.config import DB_PATH, COMPETITIONS

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA busy_timeout=5000;

CREATE TABLE IF NOT EXISTS competitions (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    code TEXT UNIQUE NOT NULL,
    country TEXT,
    emblem_url TEXT,
    current_season INTEGER,
    current_matchday INTEGER,
    updated_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS teams (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    short_name TEXT,
    tla TEXT,
    crest_url TEXT,
    competition_id INTEGER REFERENCES competitions(id),
    attack_strength REAL,
    defense_strength REAL,
    elo_rating INTEGER DEFAULT 1500,
    xg_for REAL,
    xg_against REAL,
    form_score REAL,
    updated_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY,
    competition_id INTEGER REFERENCES competitions(id),
    home_team_id INTEGER REFERENCES teams(id),
    away_team_id INTEGER REFERENCES teams(id),
    utc_date TEXT NOT NULL,
    status TEXT DEFAULT 'SCHEDULED',
    home_score INTEGER,
    away_score INTEGER,
    matchday INTEGER,
    stage TEXT,
    minute TEXT,
    venue TEXT,
    source TEXT DEFAULT 'football-data',
    raw_json TEXT,
    updated_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS standings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competition_id INTEGER NOT NULL REFERENCES competitions(id),
    team_id INTEGER NOT NULL REFERENCES teams(id),
    position INTEGER NOT NULL,
    played INTEGER DEFAULT 0,
    won INTEGER DEFAULT 0,
    drawn INTEGER DEFAULT 0,
    lost INTEGER DEFAULT 0,
    gf INTEGER DEFAULT 0,
    ga INTEGER DEFAULT 0,
    gd INTEGER DEFAULT 0,
    points INTEGER DEFAULT 0,
    form TEXT,
    updated_at TEXT DEFAULT (datetime('now')),
    UNIQUE(competition_id, team_id)
);

CREATE TABLE IF NOT EXISTS match_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id INTEGER NOT NULL REFERENCES matches(id),
    minute TEXT,
    type TEXT NOT NULL,
    player_name TEXT NOT NULL,
    team_id INTEGER REFERENCES teams(id),
    side TEXT,
    detail TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS match_lineups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id INTEGER NOT NULL REFERENCES matches(id),
    team_id INTEGER NOT NULL REFERENCES teams(id),
    player_name TEXT NOT NULL,
    position TEXT,
    shirt_number INTEGER,
    is_starter INTEGER DEFAULT 1,
    formation TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS head2head (
    team1_id INTEGER,
    team2_id INTEGER,
    played INTEGER DEFAULT 0,
    team1_wins INTEGER DEFAULT 0,
    draws INTEGER DEFAULT 0,
    team2_wins INTEGER DEFAULT 0,
    PRIMARY KEY (team1_id, team2_id)
);

CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id INTEGER REFERENCES matches(id),
    home_win REAL NOT NULL,
    draw REAL NOT NULL,
    away_win REAL NOT NULL,
    expected_home_goals REAL,
    expected_away_goals REAL,
    model_version TEXT DEFAULT 'poisson_v1',
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS chat_sessions (
    session_id TEXT PRIMARY KEY,
    nickname TEXT NOT NULL,
    avatar_color TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room TEXT NOT NULL DEFAULT 'global',
    session_id TEXT,
    nickname TEXT NOT NULL,
    avatar_color TEXT NOT NULL,
    message TEXT NOT NULL,
    reply_to_id INTEGER,
    reactions TEXT DEFAULT '{}',
    is_system INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_matches_comp ON matches(competition_id);
CREATE INDEX IF NOT EXISTS idx_matches_date ON matches(utc_date);
CREATE INDEX IF NOT EXISTS idx_matches_status ON matches(status);
CREATE INDEX IF NOT EXISTS idx_standings_comp ON standings(competition_id);
CREATE INDEX IF NOT EXISTS idx_events_match ON match_events(match_id);
CREATE INDEX IF NOT EXISTS idx_lineups_match ON match_lineups(match_id);
CREATE INDEX IF NOT EXISTS idx_chat_room_id ON chat_messages(room, id);
"""


def init_db(wipe_wc_data: bool = False):
    conn = sqlite3.connect(DB_PATH)
    if wipe_wc_data:
        # Drop legacy WC-specific tables if they exist
        drop_tables = [
            "vip_users", "rewarded_users", "rewarded_sessions", "quiz_scores",
            "user_posts", "user_follows", "user_profiles", "trends", "articles"
        ]
        for t in drop_tables:
            conn.execute(f"DROP TABLE IF EXISTS {t}")
        # Clear legacy match data
        conn.execute("DROP TABLE IF EXISTS matches")
        conn.execute("DROP TABLE IF EXISTS teams")
        conn.execute("DROP TABLE IF EXISTS standings")
        conn.execute("DROP TABLE IF EXISTS match_events")
        conn.execute("DROP TABLE IF EXISTS match_lineups")
        conn.execute("DROP TABLE IF EXISTS chat_messages")
        conn.execute("DROP TABLE IF EXISTS chat_sessions")
        conn.commit()

    conn.executescript(SCHEMA)

    # Seed competitions metadata
    for c in COMPETITIONS:
        conn.execute(
            """INSERT INTO competitions (id, name, code, country, emblem_url)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
               name=excluded.name, code=excluded.code,
               country=excluded.country, emblem_url=excluded.emblem_url,
               updated_at=datetime('now')""",
            (c["id"], c["name"], c["code"], c["country"], c["emblem"])
        )
    conn.commit()
    conn.close()


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


if __name__ == "__main__":
    init_db(wipe_wc_data=True)
    print(f"Database initialized and wiped legacy WC data at {DB_PATH}")
