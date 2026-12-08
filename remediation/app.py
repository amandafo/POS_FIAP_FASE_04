"""Authenticated Alertmanager receiver with bounded Kubernetes remediation."""

import hmac
import json
import logging
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from flask import Flask, jsonify, request

app = Flask(__name__)
logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("self-healing")
lock = threading.Lock()
last_restart = 0.0
COOLDOWN = 300


def emit(event, **fields):
    log.info(json.dumps({"event": event, **fields}))


def notify(alert, resolved):
    """External integrations are optional locally, but required for final delivery."""
    labels = alert.get("labels", {})
    key = alert.get("fingerprint") or "togglemaster-flag-service"
    summary = alert.get("annotations", {}).get("summary", "ToggleMaster incident")
    status = "resolved" if resolved else "firing"
    routing_key = os.getenv("PAGERDUTY_ROUTING_KEY", "")
    if routing_key:
        body = {
            "routing_key": routing_key,
            "event_action": "resolve" if resolved else "trigger",
            "dedup_key": key,
        }
        if not resolved:
            body["payload"] = {
                "summary": summary,
                "source": os.getenv("INCIDENT_SOURCE", "togglemaster-local"),
                "severity": "critical",
                "custom_details": labels,
            }
        try:
            requests.post(
                "https://events.pagerduty.com/v2/enqueue", json=body, timeout=8
            ).raise_for_status()
            emit("pagerduty_accepted", status=status, fingerprint=key)
        except requests.RequestException:
            emit("pagerduty_failed", status=status)  # Never log URLs or credentials.
    webhook = os.getenv("DISCORD_WEBHOOK_URL", "")
    if webhook:
        try:
            requests.post(
                webhook,
                json={
                    "content": f"[{status.upper()}] {summary}\nServiço: flag-service\nRunbook: docs/FASE_04_RUNBOOK.md\nAção: reinício controlado, cooldown de 5 min."
                },
                timeout=8,
            ).raise_for_status()
            emit("chatops_accepted", status=status)
        except requests.RequestException:
            emit("chatops_failed", status=status)


def restart():
    token = Path("/var/run/secrets/kubernetes.io/serviceaccount/token").read_text().strip()
    host = os.environ["KUBERNETES_SERVICE_HOST"]
    port = os.getenv("KUBERNETES_SERVICE_PORT_HTTPS", "443")
    # Target is fixed, never taken from untrusted webhook payload.
    url = f"https://{host}:{port}/apis/apps/v1/namespaces/togglemaster/deployments/flag-service"
    stamp = datetime.now(timezone.utc).isoformat()
    response = requests.patch(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/strategic-merge-patch+json",
        },
        json={
            "spec": {
                "template": {"metadata": {"annotations": {"togglemaster/self-healing-at": stamp}}}
            }
        },
        verify="/var/run/secrets/kubernetes.io/serviceaccount/ca.crt",
        timeout=10,
    )
    response.raise_for_status()
    emit("rollout_restart", deployment="flag-service", timestamp=stamp)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/alerts")
def alerts():
    global last_restart
    token = os.getenv("WEBHOOK_TOKEN", "")
    if not token or not hmac.compare_digest(
        request.headers.get("Authorization", ""), f"Bearer {token}"
    ):
        return jsonify(error="unauthorized"), 401
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("alerts"), list):
        return jsonify(error="invalid Alertmanager payload"), 400
    actions = []
    for alert in body["alerts"]:
        if not isinstance(alert, dict):
            return jsonify(error="invalid alert"), 400
        labels = alert.get("labels", {})
        if (
            labels.get("alertname") != "ToggleMasterHighErrorRate"
            or labels.get("service_name") != "flag-service"
        ):
            actions.append("ignored")
            continue
        resolved = alert.get("status", body.get("status")) == "resolved"
        if resolved:
            notify(alert, True)
            emit("incident_resolved")
            actions.append("resolved")
            continue
        if alert.get("status", body.get("status")) != "firing":
            return jsonify(error="invalid alert status"), 400
        with lock:
            if last_restart and time.monotonic() - last_restart < COOLDOWN:
                emit("cooldown_skip")
                actions.append("cooldown")
                continue
            notify(alert, False)
            try:
                restart()
            except (requests.RequestException, OSError, KeyError):
                emit("restart_failed")
                return jsonify(error="restart failed; Alertmanager may retry"), 503
            last_restart = time.monotonic()
            actions.append("restarted")
    return jsonify(actions=actions)
