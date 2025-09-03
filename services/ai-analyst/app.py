import json
import os
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

import orjson
import yaml
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

from llm import analyze_with_llm
from teams import send_teams_text
from actions import run_action


DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
INCIDENTS_FILE = DATA_DIR / "incidents.json"
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8787")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()


def _log(level: str, msg: str, **kwargs: Any) -> None:
    if level == "ERROR" or LOG_LEVEL in ("DEBUG", "INFO"):
        extra = f" {kwargs}" if kwargs else ""
        print(f"[{level}] {msg}{extra}")


class Incident(BaseModel):
    id: str
    alert: Dict[str, Any]
    summary: str
    severity: str
    proposed_action: Dict[str, Any]
    status: str  # pending|approved|rejected|executed|failed


def load_store() -> Dict[str, Any]:
    if INCIDENTS_FILE.exists():
        try:
            return json.loads(INCIDENTS_FILE.read_text())
        except Exception:
            return {"incidents": {}}
    return {"incidents": {}}


def save_store(store: Dict[str, Any]) -> None:
    INCIDENTS_FILE.write_text(json.dumps(store, indent=2))


def load_playbooks() -> Dict[str, Any]:
    playbooks_dir = Path(__file__).parent / "playbooks"
    play = {}
    if playbooks_dir.exists():
        for f in playbooks_dir.glob("*.yml"):
            try:
                play[f.stem] = yaml.safe_load(f.read_text())
            except Exception:
                continue
    return play


app = FastAPI(title="AI Analyst for Wazuh", version="0.1.0")


@app.post("/alert")
async def receive_alert(request: Request) -> Dict[str, Any]:
    try:
        payload = await request.json()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {e}")

    playbooks = load_playbooks()
    analysis = await analyze_with_llm(payload, playbooks)

    incident = Incident(
        id=str(uuid.uuid4()),
        alert=payload,
        summary=analysis.get("summary", "Alert received"),
        severity=analysis.get("severity", "low"),
        proposed_action=analysis.get("proposed_action", {"name": "noop", "reason": "No action"}),
        status="pending",
    )

    store = load_store()
    store.setdefault("incidents", {})[incident.id] = incident.model_dump()
    save_store(store)

    approve_url = f"{PUBLIC_BASE_URL}/approve/{incident.id}"
    reject_url = f"{PUBLIC_BASE_URL}/reject/{incident.id}"
    text = (
        f"AI Analyst Incident\n"
        f"ID: {incident.id}\n"
        f"Severity: {incident.severity}\n"
        f"Summary: {incident.summary}\n\n"
        f"Proposed: {incident.proposed_action.get('name')} — {incident.proposed_action.get('reason')}\n\n"
        f"Approve: {approve_url}\n"
        f"Reject: {reject_url}"
    )
    await send_teams_text(text)
    _log("INFO", "Incident created", id=incident.id)
    return {"incident_id": incident.id}


def _get_incident(incident_id: str) -> Incident:
    store = load_store()
    inc = store.get("incidents", {}).get(incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    return Incident(**inc)


def _put_incident(incident: Incident) -> None:
    store = load_store()
    store.setdefault("incidents", {})[incident.id] = incident.model_dump()
    save_store(store)


@app.get("/approve/{incident_id}")
async def approve_incident(incident_id: str) -> Dict[str, Any]:
    incident = _get_incident(incident_id)
    if incident.status not in ("pending", "rejected"):
        return {"status": incident.status, "message": "Already processed"}
    incident.status = "approved"
    _put_incident(incident)

    # Execute action after approval
    try:
        result = await run_action(incident.proposed_action, incident.alert)
        incident.status = "executed"
        _put_incident(incident)
        await send_teams_text(f"Incident {incident.id}: action executed. Result: {result}")
        return {"incident_id": incident.id, "status": incident.status, "result": result}
    except Exception as e:
        incident.status = "failed"
        _put_incident(incident)
        await send_teams_text(f"Incident {incident.id}: action failed. Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/reject/{incident_id}")
async def reject_incident(incident_id: str) -> Dict[str, Any]:
    incident = _get_incident(incident_id)
    if incident.status not in ("pending", "approved"):
        return {"status": incident.status, "message": "Already processed"}
    incident.status = "rejected"
    _put_incident(incident)
    await send_teams_text(f"Incident {incident.id}: rejected. No action taken.")
    return {"incident_id": incident.id, "status": incident.status}


@app.get("/healthz")
async def health() -> Dict[str, Any]:
    return {"ok": True}

