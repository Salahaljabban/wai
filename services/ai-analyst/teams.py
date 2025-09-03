import os
from typing import Any

import httpx


TEAMS_WEBHOOK_URL = os.getenv("TEAMS_WEBHOOK_URL")


async def send_teams_text(text: str) -> None:
    if not TEAMS_WEBHOOK_URL:
        print(f"[TEAMS:DRY] {text}")
        return
    payload: dict[str, Any] = {"text": text}
    async with httpx.AsyncClient(timeout=15) as client:
        await client.post(TEAMS_WEBHOOK_URL, json=payload)

