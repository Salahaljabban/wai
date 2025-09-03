AI Analyst + Docker (FastAPI + Ollama)

Overview
- FastAPI service that analyzes Wazuh alerts with a local or online LLM, asks for approval via Microsoft Teams, and executes simple actions only after approval.
- Docker-based with optional Ollama for a local LLM.

What’s Included
- docker-compose.yml: Orchestrates ai-analyst and ollama containers.
- services/ai-analyst: FastAPI app with LLM, Teams, and action utilities.
- integration/custom-ai-forward.py: Wazuh integration script to forward alerts to the API.

Quick Start
1) Copy env file
   cp .env.example .env
   # Optionally set TEAMS_WEBHOOK_URL for Teams notifications.

2) Bring up services
   docker compose up -d --build

3) Pull a local model (optional, recommended)
   # In another terminal:
   docker exec -it ollama ollama pull llama3.1:8b-instruct

4) Test the API
   curl -s http://127.0.0.1:8787/healthz
   # Send a fake alert
   curl -s -X POST http://127.0.0.1:8787/alert \
     -H 'content-type: application/json' \
     -d '{"rule": {"description": "SSH brute force"}, "data": {"srcip": "203.0.113.10"}}'

5) Approvals
- Check Teams or console logs for an approval message with Approve/Reject links.
- Approve: http://127.0.0.1:8787/approve/<incident_id>
- Reject: http://127.0.0.1:8787/reject/<incident_id>

Wazuh Integration
- This repo provides a simple forwarder script for Wazuh Manager containers:
  integration/custom-ai-forward.py

Mount the script in your Wazuh Manager container (examples):
- If using docker run: add -v $(pwd)/integration/custom-ai-forward.py:/var/ossec/integrations/custom-ai-forward.py:ro
- If using compose: add the same volume under manager service.

Enable the custom integration in ossec.conf (inside the manager):
  <integration>
    <name>custom-ai-forward</name>
    <level>7</level>
    <alert_format>json</alert_format>
    <command>/var/ossec/integrations/custom-ai-forward.py</command>
  </integration>

Note: Set environment variable AI_ANALYST_URL in the manager container if the AI service is not resolvable as http://ai-analyst:8787/alert.

Actions and Safety
- By default DRY_RUN=true to avoid making host changes.
- To actually run actions like iptables, you may need to run the ai-analyst container with privileged and possibly host networking. This is commented in docker-compose.yml; enable cautiously.

Switching LLMs
- Local (default): LLM_PROVIDER=ollama, OLLAMA_HOST=http://ollama:11434
- OpenAI: set LLM_PROVIDER=openai, OPENAI_API_KEY, and optionally OPENAI_MODEL (default gpt-4o-mini) and OPENAI_BASE_URL.
- OpenRouter: set LLM_PROVIDER=openrouter, OPENROUTER_API_KEY, and optionally OPENROUTER_MODEL (default openrouter/auto), OPENROUTER_BASE_URL, OPENROUTER_SITE_URL, OPENROUTER_APP_NAME.

Notes
- The service requests structured JSON output; if the provider/model doesn’t support JSON mode, the system prompt still instructs a JSON-only reply. The service falls back to a safe heuristic if parsing fails.

Files to Know
- docker-compose.yml: root compose file
- services/ai-analyst/app.py: FastAPI API
- services/ai-analyst/llm.py: LLM provider logic
- services/ai-analyst/actions.py: Simple response actions
- services/ai-analyst/teams.py: Teams webhook sender
- services/ai-analyst/playbooks/*.yml: Lightweight runbooks
- integration/custom-ai-forward.py: Wazuh → AI forwarder
