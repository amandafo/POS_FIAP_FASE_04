# Testes de aceitação e cobertura do enunciado

Execute no WSL, a partir de `~/fiap/fase_04`.

## Laboratório AWS

Com o cluster ativo, execute:

```bash
source scripts/aws/common.sh
assert_cluster
make aws-open
.local/venv/bin/python scripts/aws/e2e.py
.local/venv/bin/python -u scripts/aws/incident.py --require-discord
.local/venv/bin/python scripts/aws/e2e.py
```

Confira o `PASS` do primeiro E2E, o disparo de `ToggleMasterHighErrorRate`,
a troca do pod, a volta do HTTP 200 e o `PASS` da regressão. O script de
incidente também confere a aceitação da abertura e da resolução pelas duas
integrações. Os registros ficam em `.local/aws/evidence/`. Para preparar o
ambiente consulte o [guia AWS](FASE_04_AWS.md).

## Laboratório local

O comando consolidado é `make phase4-validate`. Ele executa o pipeline, a prova
real, a captura e as auditorias. Para repetir somente a validação de execução
depois de um pipeline já aprovado, use `bash scripts/local/test-all.sh --runtime-only`.
Esse teste reinicia automaticamente o flag-service por meio de uma falha controlada.

```bash
make phase4-check
bash scripts/local/pipeline.sh
bash scripts/local/validate-live.sh
.local/venv/bin/python scripts/local/capture.py
python3 scripts/local/audit.py
bash scripts/local/external-check.sh
```

O `audit.py` grava resultados PASS/FAIL/PENDING em `.local/evidence/audit.json`.
Use `--require-external` para obter código de saída não zero enquanto houver
requisitos externos ou acadêmicos pendentes. O modo local não transforma esses
itens em PASS. Credenciais configuradas não são consideradas evidência de entrega.

`external-check.sh` faz apenas consultas: busca o trace dos cinco serviços no
New Relic, confere um incidente PagerDuty e seu alert_key, e lê uma mensagem
Discord. Configure as credenciais de leitura e IDs opcionais descritos em
`.local.env.example`. O script devolve código 2 quando há pendências; a checagem
visual do Service Map e os prints continuam obrigatórios. Sem contas, a auditoria
externa não foi executada com dados reais e é registrada como PENDING.

| Requisito | Verificação |
|---|---|
| Base cumulativa com cinco serviços | Testes Go/Python, health checks e deployments disponíveis |
| IaC | Terraform validate e plan com exit code 0 / No changes |
| DevSecOps | Ruff, gofmt, go vet, Bandit, gosec e Trivy em dependências e seis imagens |
| CI | Workflow phase4-local.yml valida IaC, testes, segurança e imagens |
| CD/GitOps | Pipeline local atualiza snapshot após gates; ArgoCD Synced e Healthy |
| Helm no GitOps | Applications monitoring/loki/metrics-server apontam charts versionados |
| Prometheus | Query real dos contadores HTTP dos quatro serviços com endpoints funcionais |
| Analytics | Consumo de SQS, registro no DynamoDB e span consumidor no trace E2E |
| Loki | Query de logs dos contêineres no namespace togglemaster |
| Grafana | Dashboard provisionado, aberto no navegador e capturado de verdade |
| Collector | Exportações reais provadas pelas queries e pelo trace, além do gateway/agente em execução |
| Distributed tracing | Um único trace deve conter os cinco serviços; trace ID também fica no item DynamoDB |
| Alerta inteligente | Injeção de 500 e captura do alerta ativo do Alertmanager |
| Self-healing | Log de rollout, troca do UID do pod e GET funcional após recuperação |
| Autenticação/RBAC | Testes de rejeição de webhook, cooldown e escopo do Role Kubernetes |
| APM comercial e Service Map | Validação real na conta New Relic, conforme guia de integrações; pendente sem conta |
| Incidente e ChatOps | Incidente real no PagerDuty e notificação real Discord; pendente sem contas |
| Kubernetes gerenciado | Não atendido por Kind sem aceite do professor |

O E2E usa flags únicas para evitar cache e confirmar o fluxo completo. O teste de
incidente mantém health checks saudáveis para provar que a ação corretiva veio
do alerta. Aguarde cinco minutos entre demonstrações devido ao cooldown.

`phase4-incident` modifica somente um marcador no pod e recupera a aplicação.
Em caso de interrupção, siga o procedimento de cancelamento do runbook.
Não execute testes de incidente durante gravação de uma operação que precise
permanecer disponível.

O script `capture.py` usa dependências de `requirements-dev.txt`:

```bash
.local/venv/bin/pip install -r requirements-dev.txt
.local/venv/bin/playwright install chromium
# Bibliotecas de sistema do navegador, caso a máquina ainda não as tenha:
# sudo .local/venv/bin/playwright install-deps chromium
```

Os resultados locais ficam em `.local/evidence/`. Confira as
[evidências do vídeo de entrega](../README.md#evidências-da-gravação-final)
para acompanhar a execução gravada na AWS.
