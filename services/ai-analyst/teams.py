import json
import os
from typing import Any

import httpx


TEAMS_WEBHOOK_URL = os.getenv("TEAMS_WEBHOOK_URL")
TEAM_ID = os.getenv("TEAM_ID")
CHANNEL_ID = os.getenv("CHANNEL_ID")
CLIENT_ID = os.getenv("APPLICATION_CLIENT_ID")
CLIENT_SECRET = os.getenv("SECRET_VALUE")
TENANT_ID = os.getenv("DIRECTORY_TENANT_ID")


async def get_access_token() -> str:
    """Get access token for Microsoft Graph API"""
    if not all([CLIENT_ID, CLIENT_SECRET, TENANT_ID]):
        raise Exception("Missing Teams authentication credentials")
    
    token_url = f"https://login.microsoftonline.com/{TENANT_ID}/oauth2/v2.0/token"
    token_data = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "scope": "https://graph.microsoft.com/.default",
        "grant_type": "client_credentials"
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(token_url, data=token_data)
        response.raise_for_status()
        return response.json()["access_token"]


async def send_via_power_automate(text: str) -> None:
    """Send message via Power Automate webhook.

    Builds an Adaptive Card and wraps it under body.attachments to align with flows
    that iterate: triggerBody()?['body']?['attachments'].
    """
    # Parse incident details from text (compat with current app message format)
    lines = text.split('\n')
    incident_id = ""
    severity = "medium"
    summary = "Security Alert"

    for line in lines:
        if line.startswith("ID: "):
            incident_id = line.replace("ID: ", "").strip()
        elif line.startswith("Severity: "):
            severity = line.replace("Severity: ", "").strip()
        elif line.startswith("Summary: "):
            summary = line.replace("Summary: ", "").strip()

    # Extract approve/reject URLs
    approve_url = ""
    reject_url = ""
    for line in lines:
        if line.startswith("Approve: "):
            approve_url = line.replace("Approve: ", "").strip()
        elif line.startswith("Reject: "):
            reject_url = line.replace("Reject: ", "").strip()

    # Build Adaptive Card content
    card = {
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "type": "AdaptiveCard",
        "version": "1.5",
        "body": [
            {"type": "TextBlock", "text": "Wazuh AI Analyst Alert", "weight": "Bolder", "size": "Medium"},
            {
                "type": "FactSet",
                "facts": [
                    {"title": "Incident ID", "value": incident_id or "n/a"},
                    {"title": "Severity", "value": (severity or "medium").upper()},
                    {"title": "Summary", "value": summary or "Security Alert"}
                ]
            }
        ],
        "actions": [
            {"type": "Action.OpenUrl", "title": "Approve", "url": approve_url or ""},
            {"type": "Action.OpenUrl", "title": "Reject", "url": reject_url or ""}
        ]
    }

    # Preferred structure for Power Automate flows
    payload = {
        "body": {
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "content": card
                }
            ]
        },
        # Keep prior flat fields for backward compatibility / troubleshooting
        "incident_id": incident_id,
        "severity": severity,
        "summary": summary,
        "text": text,
        "approve_url": approve_url,
        "reject_url": reject_url,
        "join_code": "v1f7yu7"
    }

    # Debug (truncate to avoid log spam)
    debug_out = {
        "has_body": bool(payload.get("body")),
        "has_attachments": bool(payload.get("body", {}).get("attachments")),
        "attachment_contentType": payload.get("body", {}).get("attachments", [{}])[0].get("contentType"),
        "incident_id": incident_id,
        "severity": severity,
        "summary": (summary or "")[:60]
    }
    print(f"[TEAMS:POWER_AUTOMATE_DEBUG] Payload shape: {json.dumps(debug_out)}")

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(TEAMS_WEBHOOK_URL, json=payload)
        if response.status_code in (200, 202):
            print(f"[TEAMS:POWER_AUTOMATE_SENT] Status: {response.status_code} - {summary[:50]}...")
        else:
            print(f"[TEAMS:POWER_AUTOMATE_ERROR] Status: {response.status_code} - {response.text[:200]}")
            raise Exception(f"Power Automate error: {response.status_code}")


async def send_via_graph_api(text: str) -> None:
    """Send message via Microsoft Graph API"""
    access_token = await get_access_token()
    
    # Parse incident details from text
    lines = text.split('\n')
    incident_id = ""
    severity = "medium"
    summary = "Security Alert"
    
    for line in lines:
        if line.startswith("ID: "):
            incident_id = line.replace("ID: ", "").strip()
        elif line.startswith("Severity: "):
            severity = line.replace("Severity: ", "").strip()
        elif line.startswith("Summary: "):
            summary = line.replace("Summary: ", "").strip()
    
    # Graph API message payload - 2024 compliant format
    html_content = f"""🚨 <strong>Wazuh AI Analyst Alert</strong><br/><br/>
💡 <strong>Join team with code: <code>v1f7yu7</code></strong><br/><br/>
<strong>Incident ID:</strong> {incident_id}<br/>
<strong>Severity:</strong> {severity.upper()}<br/>
<strong>Summary:</strong> {summary}<br/><br/>
{text.replace(chr(10), '<br/>')}"""
    
    message_payload = {
        "body": {
            "contentType": "html",
            "content": html_content
        }
    }
    
    # Send to Teams channel via Graph API
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }
    
    graph_url = f"https://graph.microsoft.com/v1.0/teams/{TEAM_ID}/channels/{CHANNEL_ID}/messages"
    
    async with httpx.AsyncClient() as client:
        response = await client.post(graph_url, json=message_payload, headers=headers)
        if response.status_code == 201:
            print(f"[TEAMS:GRAPH_SENT] Status: {response.status_code} - {summary[:50]}...")
        else:
            error_text = response.text
            print(f"[TEAMS:GRAPH_ERROR] Status: {response.status_code} - {error_text[:200]}...")
            
            # Check for specific error patterns
            if "application-only" in error_text.lower() or "migration" in error_text.lower():
                print(f"[TEAMS:GRAPH_INFO] Application-only authentication restricted for regular messaging")
            elif "BadRequest" in error_text and "StartObject" in error_text:
                print(f"[TEAMS:GRAPH_INFO] JSON payload structure issue - may need simpler format")
            
            raise Exception(f"Graph API error: {response.status_code}")


async def send_teams_text(text: str) -> None:
    # Debug output
    has_graph_creds = all([TEAM_ID, CHANNEL_ID, CLIENT_ID, CLIENT_SECRET, TENANT_ID])
    print(f"[TEAMS:DEBUG] Power Automate webhook available: {bool(TEAMS_WEBHOOK_URL)}")
    print(f"[TEAMS:DEBUG] Graph API creds available: {has_graph_creds}")
    
    # Use Power Automate webhook if available (preferred method)
    if TEAMS_WEBHOOK_URL:
        try:
            await send_via_power_automate(text)
            return
        except Exception as e:
            print(f"[TEAMS:POWER_AUTOMATE_ERROR] {e}")
            # Fall back to Graph API if available
    
    # Try Graph API as fallback if credentials are available
    if has_graph_creds:
        try:
            await send_via_graph_api(text)
            return
        except Exception as e:
            print(f"[TEAMS:GRAPH_ERROR] {e}")
    
    # Final fallback - dry run
    print(f"[TEAMS:DRY] {text}")
