import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "eap_sports.db"

FOOTBALL_DATA_KEY = os.getenv("FOOTBALL_DATA_API_KEY", "")

# Target Competitions (football-data.org IDs & metadata)
COMPETITIONS = [
    {"id": 2014, "code": "PD", "name": "La Liga", "country": "Spain", "emblem": "https://crests.football-data.org/PD.png"},
    {"id": 2021, "code": "PL", "name": "Premier League", "country": "England", "emblem": "https://crests.football-data.org/PL.png"},
    {"id": 2019, "code": "SA", "name": "Serie A", "country": "Italy", "emblem": "https://crests.football-data.org/SA.png"},
    {"id": 2002, "code": "BL1", "name": "Bundesliga", "country": "Germany", "emblem": "https://crests.football-data.org/BL1.png"},
    {"id": 2015, "code": "FL1", "name": "Ligue 1", "country": "France", "emblem": "https://crests.football-data.org/FL1.png"},
    {"id": 2001, "code": "CL", "name": "Champions League", "country": "Europe", "emblem": "https://crests.football-data.org/CL.png"},
]

COMPETITION_IDS = [c["id"] for c in COMPETITIONS]
COMPETITION_CODES = {c["code"]: c["id"] for c in COMPETITIONS}
COMPETITION_BY_ID = {c["id"]: c for c in COMPETITIONS}
