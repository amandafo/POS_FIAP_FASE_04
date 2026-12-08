# Runbook - ToggleMaster Fase 4

## Alerta

`ToggleMasterHighErrorRate`: mais de 5% de respostas 5xx no `flag-service`,
calculados em uma janela de 1 minuto, por pelo menos 30 segundos. O health check
não participa da métrica. Sem tráfego, não há evidência suficiente para disparar.
O agrupamento e o intervalo de repetição do Alertmanager reduzem notificações repetidas.

## Diagnóstico

1. Abra http://localhost:3000, dashboard **ToggleMaster - Fase 4**.
2. Confira erro, latência p95, CPU e memória.
3. Em Explore / Loki, use `{k8s_namespace_name="togglemaster"}`.
4. Filtre os logs pelo `trace_id`; abra o trace no Tempo local ou no New Relic,
   quando configurado. O endpoint `/evaluate` devolve `X-Trace-ID`.
5. Confira `kubectl -n togglemaster get pods` e os eventos do namespace.

## Resposta automática

O Alertmanager envia um webhook com token Bearer para o receiver interno.
O receiver reconhece somente esse alerta e o serviço `flag-service`.
Se configurado, abre/resolve evento no PagerDuty e publica a notificação no Discord.
Em estado firing, altera uma annotation do Deployment para provocar um rollout.
O RBAC só permite `get` e `patch` nesse Deployment. Não existe shell arbitrário
nem nome de recurso controlado pelo payload.

Há um cooldown de 5 minutos em memória e um único worker do receiver. Isso
previne uma sequência rápida de rollouts; o cooldown se perde se o próprio
receiver for reiniciado. Não é uma solução de deduplicação durável de produção.
Falhas na API Kubernetes devolvem 503 para permitir retry do Alertmanager.
Falhas externas são registradas com `pagerduty_failed` ou `chatops_failed`, sem
expor a URL ou a credencial. A recuperação local continua nesses casos.

## Demonstração controlada

Execute `make phase4-open` e `make phase4-incident`.
O script cria um marcador no `/tmp` do pod do flag-service. A instrumentação,
habilitada apenas no perfil local, passa a responder 500 nas rotas funcionais.
O health check continua respondendo, de modo que o reinício seja provocado pela
automação de alerta, e não pela liveness probe.

O script gera tráfego, aguarda a substituição do pod e verifica a API recuperada.
O novo pod não possui o marcador. Os registros ficam em `.local/evidence/`.
Reabrir o port-forward do flag-service é necessário após a troca do pod.

Essa falha foi escolhida porque um reinício a corrige. Reiniciar um microsserviço
não recupera um banco desligado; em um incidente real, investigue a dependência.

## Se não recuperar

```bash
kubectl -n observability logs deployment/self-healing --since=10m
kubectl -n observability logs deployment/otel-collector --tail=100
kubectl -n togglemaster describe deployment flag-service
kubectl -n togglemaster get events --sort-by=.lastTimestamp
```

Confira o alerta em http://localhost:9090/alerts e sua entrega em
http://localhost:9093. Verifique a saúde do Collector e a existência de tráfego.
Para cancelar manualmente a injeção:

```bash
kubectl -n togglemaster exec deployment/flag-service -- rm -f /tmp/inject-failure
```

## Dados locais

O PostgreSQL usa PVC. SQS, Redis, DynamoDB, Loki e Tempo são efêmeros neste
laboratório. Execute `make phase4-init` se o DynamoDB reiniciar. Destruir o cluster
remove os dados e não toca em nenhuma conta AWS. O Terraform está em `infra-local/`;
o Terraform AWS original permanece em `infra/`.
## Operação no EKS

No WSL, carregue `source scripts/aws/common.sh` e execute `assert_cluster`.
Use `make aws-open` para acessar Grafana na porta 23000 e Alertmanager na 19093.
Para a simulação no laboratório, execute `.local/venv/bin/python scripts/aws/incident.py`.
O script injeta o marcador, aguarda o alerta e verifica a recuperação sem reinício
manual.

Na triagem, compare o fingerprint em `.local/aws/evidence/alert-firing.json`
com o Alert Key no PagerDuty e com o log do receiver. Consulte
`kubectl -n observability logs deployment/self-healing --since=10m` e
`kubectl -n togglemaster rollout status deployment/flag-service`. Confirme o HTTP
200 e execute o E2E após a recuperação. Se a automação falhar na simulação e o
mesmo pod continuar de pé, retire o marcador para restaurar o serviço e registre
a validação como falha.
