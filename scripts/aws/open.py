"""Open loopback-only EKS forwards, validating existing PID command lines."""
import os
import signal
import socket
import subprocess
import time
from pathlib import Path

root = Path(__file__).resolve().parents[2]
ports = root / ".local/aws/ports"
ports.mkdir(parents=True, exist_ok=True)
targets = [("togglemaster", service, 18001 + i, 8001 + i) for i, service in enumerate(["auth-service", "flag-service", "targeting-service", "evaluation-service", "analytics-service"])]
targets += [("observability", "monitoring-kube-prometheus-prometheus", 19090, 9090), ("observability", "monitoring-kube-prometheus-alertmanager", 19093, 9093), ("observability", "monitoring-grafana", 23000, 80), ("observability", "tempo", 23200, 3200), ("observability", "loki", 23100, 3100), ("argocd", "argocd-server", 18080, 80)]
for namespace, service, local, remote in targets:
    pidfile = ports / (service + ".pid")
    if pidfile.exists():
        pid = int(pidfile.read_text())
        command_file = Path(f"/proc/{pid}/cmdline")
        command = command_file.read_bytes().decode().replace("\0", " ") if command_file.exists() else ""
        if "kubectl" in command and "port-forward" in command and f"{local}:{remote}" in command and "service/" + service in command:
            os.kill(pid, signal.SIGTERM)
    with (ports / (service + ".log")).open("w") as log:
        proc = subprocess.Popen(["kubectl", "-n", namespace, "port-forward", "--address=127.0.0.1", "service/" + service, f"{local}:{remote}"], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    pidfile.write_text(str(proc.pid))
deadline = time.monotonic() + 45
pending = list(targets)
while pending and time.monotonic() < deadline:
    for target in pending[:]:
        try:
            with socket.create_connection(("127.0.0.1", target[2]), timeout=.5):
                pending.remove(target)
        except OSError:
            pass
    if pending:
        time.sleep(1)
if pending:
    raise SystemExit("Portas indisponiveis: " + ", ".join(t[1] for t in pending) + "; consultar .local/aws/ports/*.log")
print("Portas AWS: APIs 18001–18005, Grafana 23000, ArgoCD 18080, Prometheus 19090.")
