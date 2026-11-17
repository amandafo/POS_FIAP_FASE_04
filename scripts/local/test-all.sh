#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
if [[ ${1:-} != --runtime-only ]]; then
  bash scripts/local/pipeline.sh 2>&1 | tee .local/evidence/pipeline.log
fi
bash scripts/local/validate-live.sh 2>&1 | tee .local/evidence/live-validation.log
.local/venv/bin/python scripts/local/capture.py
python3 scripts/local/audit.py | tee .local/evidence/audit.txt
if bash scripts/local/external-check.sh; then
  echo 'Consultas externas aprovadas.'
else
  code=$?
  if [[ $code != 2 ]]; then exit "$code"; fi
  echo 'Contas/evidências externas pendentes; consulte external-audit.json.'
fi
echo 'Validação local concluída. Consulte auditorias para os requisitos externos e acadêmicos.'
