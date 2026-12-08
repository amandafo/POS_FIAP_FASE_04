"""Generate bounded real business traffic for the AWS dashboards."""
import argparse
import json
import subprocess
import time
import urllib.request
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--seconds", type=int, default=180)
args = parser.parse_args()
root = Path(__file__).resolve().parents[2]
flag = json.loads((root / ".local/aws/evidence/e2e.json").read_text())["flag"]
secret = json.loads(subprocess.check_output(["aws", "secretsmanager", "get-secret-value", "--secret-id", "togglemaster/fase04/application", "--query", "SecretString", "--output", "text"], text=True))
deadline = time.monotonic() + args.seconds
ok = failed = 0
while time.monotonic() < deadline:
    for port, path in [(18001, "/validate"), (18002, "/flags"), (18003, "/rules/" + flag), (18004, "/evaluate?user_id=dashboard-user&flag_name=" + flag)]:
        request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"Authorization": "Bearer " + secret["SERVICE_API_KEY"]})
        try:
            with urllib.request.urlopen(request, timeout=4) as response:
                assert response.status == 200
            ok += 1
        except (OSError, AssertionError):
            failed += 1
    time.sleep(.5)
print(json.dumps({"seconds": args.seconds, "ok": ok, "failed": failed}))
