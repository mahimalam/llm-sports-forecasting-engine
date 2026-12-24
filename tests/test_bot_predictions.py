"""The Telegram handler can compute a prediction during an API outage."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx

from bot.main import predict
from core import database


def test_predict_falls_back_to_local_model(monkeypatch, tmp_path):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "forecast.db")
    database.init_db()
    conn = database.get_conn()
    try:
        conn.executemany(
            "INSERT INTO teams (id, name) VALUES (?, ?)",
            [(1, "Home"), (2, "Away")],
        )
        conn.execute(
            "INSERT INTO matches (id, home_team_id, away_team_id, utc_date) "
            "VALUES (7, 1, 2, '2026-01-01')",
        )
        conn.commit()
    finally:
        conn.close()
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: httpx.Response(503))
    reply = AsyncMock()
    update = SimpleNamespace(message=SimpleNamespace(reply_text=reply))
    asyncio.run(predict(update, SimpleNamespace(args=["7"])))
    reply.assert_awaited_once()
    assert "Home vs Away" in reply.call_args.args[0]
    assert "xG:" in reply.call_args.args[0]
