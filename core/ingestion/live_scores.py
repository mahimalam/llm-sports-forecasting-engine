"""Live score ingestion across European leagues (ESPN soccer endpoints + football-data live)."""
import httpx
from core.config import FOOTBALL_DATA_KEY
from core.database import get_conn

# ESPN multi-league scoreboards
ESPN_LEAGUES = {
    "PD": "esp.1",
    "PL": "eng.1",
    "SA": "ita.1",
    "BL1": "ger.1",
    "FL1": "fra.1",
    "CL": "uefa.champions",
}
ESPN_GLOBAL_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/scoreboards"


def fetch_espn_live(league_code: str | None = None) -> list[dict]:
    """Fetch live scores from ESPN for specific league or all active leagues."""
    url = ESPN_GLOBAL_URL
    if league_code and league_code in ESPN_LEAGUES:
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{ESPN_LEAGUES[league_code]}/scoreboard"

    try:
        resp = httpx.get(url, timeout=10)
        if resp.status_code == 200:
            events = resp.json().get("events", [])
            return [_parse_espn_event(e) for e in events]
    except Exception:
        pass
    return []


def _parse_espn_event(event: dict) -> dict:
    """Parse a full ESPN event with events, stats, and match details."""
    comp = event.get("competitions", [{}])[0]
    competitors = comp.get("competitors", [{}, {}])
    home = next((c for c in competitors if c.get("homeAway") == "home"), {})
    away = next((c for c in competitors if c.get("homeAway") == "away"), {})
    home_id = home.get("team", {}).get("id")

    # Basic info
    status_type = event.get("status", {}).get("type", {})
    status_name = status_type.get("name", "STATUS_SCHEDULED")
    clock = event.get("status", {}).get("displayClock", "")

    result = {
        "id": event.get("id"),
        "home_team": home.get("team", {}).get("displayName", ""),
        "home_crest": home.get("team", {}).get("logo", ""),
        "away_team": away.get("team", {}).get("displayName", ""),
        "away_crest": away.get("team", {}).get("logo", ""),
        "home_score": int(home.get("score", 0)) if home.get("score") is not None else None,
        "away_score": int(away.get("score", 0)) if away.get("score") is not None else None,
        "status": status_name,
        "clock": clock,
        "period": event.get("status", {}).get("period", 0),
        "start_time": event.get("date"),
        "venue": comp.get("venue", {}).get("fullName", ""),
    }

    # Match events (goals, cards, subs)
    details = comp.get("details", [])
    match_events = []
    for d in details:
        evt_type = d.get("type", {}).get("text", "")
        clock_val = d.get("clock", {}).get("displayValue", "")
        athletes = d.get("athletesInvolved", [])
        player = athletes[0].get("displayName", "") if athletes else ""
        team_id = d.get("team", {}).get("id")
        side = "home" if team_id == home_id else "away"

        if "Goal" in evt_type:
            category = "goal"
        elif "Yellow" in evt_type:
            category = "yellow_card"
        elif "Red" in evt_type:
            category = "red_card"
        elif "Substitution" in evt_type:
            category = "sub"
        else:
            category = evt_type.lower().replace(" ", "_")

        match_events.append({
            "type": category,
            "minute": clock_val,
            "player": player,
            "side": side,
            "detail": evt_type,
        })

    result["events"] = match_events

    # Stats
    stats = {}
    for team_data, prefix in [(home, "home"), (away, "away")]:
        team_stats = team_data.get("statistics", [])
        for s in team_stats:
            name = s.get("name", "")
            value = s.get("displayValue", s.get("value", ""))
            stats[f"{prefix}_{name}"] = value

    result["stats"] = stats
    return result


def fetch_live_scores(league_code: str | None = None) -> list[dict]:
    """Fetch live scores with failover."""
    espn = fetch_espn_live(league_code)
    if espn:
        return espn
    return []
