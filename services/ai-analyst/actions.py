import os
import subprocess
from typing import Any, Dict


DRY_RUN = os.getenv("DRY_RUN", "true").lower() in ("1", "true", "yes")


async def run_action(action: Dict[str, Any], alert: Dict[str, Any]) -> Dict[str, Any]:
    name = action.get("name", "noop")
    params = action.get("parameters", {})
    if name == "block_ip":
        return await _block_ip(params, alert)
    return {"ok": True, "action": "noop"}


async def _block_ip(params: Dict[str, Any], alert: Dict[str, Any]) -> Dict[str, Any]:
    ip = params.get("ip") or alert.get("data", {}).get("srcip")
    if not ip:
        return {"ok": False, "error": "No IP provided"}
    cmd = ["iptables", "-A", "INPUT", "-s", ip, "-j", "DROP"]
    if DRY_RUN:
        return {"ok": True, "dry_run": True, "cmd": " ".join(cmd)}
    try:
        subprocess.run(cmd, check=True)
        return {"ok": True, "cmd": " ".join(cmd)}
    except Exception as e:
        return {"ok": False, "error": str(e), "cmd": " ".join(cmd)}

