import os
from unittest.mock import patch

os.environ["WEBHOOK_TOKEN"] = "test-token"
import app as module


def test_auth_and_payload():
    client = module.app.test_client()
    assert client.post("/alerts", json={}).status_code == 401
    assert (
        client.post("/alerts", json={}, headers={"Authorization": "Bearer test-token"}).status_code
        == 400
    )


def test_target_cooldown_and_resolution():
    client = module.app.test_client()
    headers = {"Authorization": "Bearer test-token"}
    alert = {
        "status": "firing",
        "labels": {"alertname": "ToggleMasterHighErrorRate", "service_name": "flag-service"},
    }
    module.last_restart = 0
    with patch.object(module, "restart") as restart, patch.object(module, "notify") as notify:
        assert client.post("/alerts", json={"alerts": [alert]}, headers=headers).json[
            "actions"
        ] == ["restarted"]
        assert client.post("/alerts", json={"alerts": [alert]}, headers=headers).json[
            "actions"
        ] == ["cooldown"]
        alert["status"] = "resolved"
        assert client.post("/alerts", json={"alerts": [alert]}, headers=headers).json[
            "actions"
        ] == ["resolved"]
        alert["labels"]["service_name"] = "auth-service"
        assert client.post("/alerts", json={"alerts": [alert]}, headers=headers).json[
            "actions"
        ] == ["ignored"]
        restart.assert_called_once()
        assert notify.call_count == 2


def test_failure_can_retry():
    client = module.app.test_client()
    module.last_restart = 0
    with patch.object(module, "restart", side_effect=OSError), patch.object(module, "notify"):
        r = client.post(
            "/alerts",
            json={
                "alerts": [
                    {
                        "status": "firing",
                        "labels": {
                            "alertname": "ToggleMasterHighErrorRate",
                            "service_name": "flag-service",
                        },
                    }
                ]
            },
            headers={"Authorization": "Bearer test-token"},
        )
        assert r.status_code == 503
        assert module.last_restart == 0
