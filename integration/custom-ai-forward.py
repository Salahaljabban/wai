#!/usr/bin/env python3
"""
Wazuh custom integration script.
Reads alert JSON from stdin and forwards to the AI Analyst service.

Usage (in ossec.conf integration block):
  <integration>
    <name>custom-ai-forward</name>
    <hook_url>not_used</hook_url>
    <level>7</level>
    <alert_format>json</alert_format>
    <command>/var/ossec/integrations/custom-ai-forward.py</command>
  </integration>

Mount into Wazuh manager container at /var/ossec/integrations/ and ensure executable.
"""
import json
import os
import sys
import urllib.request


AI_ANALYST_URL = os.getenv("AI_ANALYST_URL", "http://172.19.0.5:8787/alert")


def main():
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw)
    except Exception as e:
        print(f"[custom-ai-forward] invalid input: {e}")
        sys.exit(0)

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(AI_ANALYST_URL, data=data, headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=15)
        print("[custom-ai-forward] forwarded")
    except Exception as e:
        print(f"[custom-ai-forward] error: {e}")


if __name__ == "__main__":
    main()

