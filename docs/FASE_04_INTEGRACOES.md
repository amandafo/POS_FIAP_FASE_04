# Integrações externas da Fase 4

Nenhuma credencial AWS é necessária. A aplicação, os bancos e a stack ficam locais.
O enunciado ainda exige evidência de APM comercial, incidentes e ChatOps.

## Configurar

1. Copie `.local.env.example` para `.local.env` (arquivo ignorado pelo Git).
2. Em uma conta New Relic, obtenha uma chave de ingestão e configure
   `NEW_RELIC_LICENSE_KEY`. Ajuste o endpoint OTLP à região da sua conta.
3. No PagerDuty, crie um serviço com integração **Events API v2** e configure
   `PAGERDUTY_ROUTING_KEY`. Confira se a modalidade da sua conta permite a integração.
4. Em um canal Discord, crie um webhook e configure `DISCORD_WEBHOOK_URL`.
5. Execute os comandos abaixo no WSL. Não mostre o arquivo de credenciais no vídeo.

```bash
bash scripts/local/secrets.sh
kubectl -n observability rollout restart deployment/otel-collector deployment/self-healing
make phase4-open
make phase4-e2e
make phase4-incident
```

Os valores são enviados como Secrets por stdin, sem YAML secreto no repositório.
O Collector mantém Tempo local e passa a exportar também traces para o New Relic.
O recebimento externo precisa ser conferido na conta; a presença da chave não
comprova sucesso. Verifique também os logs do Collector, sem capturar credenciais.

## Evidências necessárias

- No New Relic: pesquisar o trace cujo ID aparece em `.local/evidence/e2e.json`.
- Conferir os cinco serviços no mapa de dependências. Gere tráfego sem cache:
  `python3 scripts/local/traffic.py --seconds 180`.
- No PagerDuty: incidente aberto automaticamente e, depois, resolvido.
- No Discord: mensagem real de firing e resolved.
- Local: alerta disparado, log `rollout_restart`, novo UID do pod e API recuperada.

Não substitua os prints externos por logs locais. Tempo é um recurso adicional
para desenvolvimento; não substitui Datadog/New Relic na avaliação.

## Escolhas técnicas

New Relic recebe OTLP nativamente, permitindo manter o Collector como ponto central
e evitar agentes específicos em cada linguagem. PagerDuty recebe eventos por API e
aceita uma chave de deduplicação para abertura e resolução. Discord recebe webhook
HTTP a partir da máquina local, sem exigir expor uma porta de entrada na internet.

Referências oficiais:

- https://docs.newrelic.com/docs/opentelemetry/best-practices/opentelemetry-otlp/
- https://developer.pagerduty.com/docs/events-api-v2/overview/
- https://docs.discord.com/developers/resources/webhook
- https://grafana.com/docs/loki/latest/send-data/otel/

## Limite acadêmico

O enunciado cita EKS/GKE/AKS e pede EKS no vídeo. Kind demonstra Kubernetes e GitOps,
mas a substituição acadêmica precisa ser aceita pelo professor. A execução local
não deve ser apresentada como execução no EKS.
