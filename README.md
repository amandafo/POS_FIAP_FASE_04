# ToggleMaster · Tech Challenge FIAP — Fase 4

O ToggleMaster controla a liberação de funcionalidades por meio de *feature flags*. A Fase 4 acrescenta observabilidade distribuída, alertas e recuperação automatizada. A entrega executou os cinco microsserviços em Amazon EKS e validou o fluxo de avaliação de uma flag até a gravação do evento de analytics. O mesmo fluxo pode ser reproduzido em Kubernetes local com Kind.

[Baixe o relatório de entrega em PDF](docs/RELATORIO_ENTREGA_FASE_04.pdf).

[Assista ao vídeo da demonstração da Fase 4 no OneDrive](https://1drv.ms/v/c/9bd3dfa9a5995552/IQD__wyNCMeZTb2aVgDkvtJTAenKEJi5Ip_tX1VJbMofZ0k?e=IKljXP).

## Arquitetura da aplicação

| Serviço | Responsabilidade |
| --- | --- |
| `auth-service` | Valida as chaves de API das requisições. |
| `flag-service` | Gerencia as flags e seus valores. |
| `targeting-service` | Mantém as regras que definem para quem cada funcionalidade é liberada. |
| `evaluation-service` | Consulta a flag e suas regras, usa Redis como cache e publica cada avaliação no SQS. |
| `analytics-service` | Consome as mensagens da fila e persiste os eventos no DynamoDB. |

O contexto de rastreamento acompanha a mensagem do SQS. Assim, a requisição HTTP e o processamento assíncrono do evento aparecem no mesmo trace, mesmo quando são executados por pods diferentes.

## Infraestrutura e configurações iniciais na AWS

### Terraform, estado remoto e rede

O Terraform provisiona o ambiente `fase04` em `us-east-1`. O estado fica em um bucket S3 com criptografia, bloqueio de acesso público, versionamento e *lockfile*. A chave `fase-04/lab/terraform.tfstate` identifica o estado deste ambiente e o versionamento permite recuperar uma versão anterior. [Configuração do ambiente](infra-aws/terraform.tfvars.example) · [Versões do estado no S3](docs/evidencias/fase_04_aws/gravacao-final/05-s3-versoes-state.jpg).

A VPC usa o bloco `10.0.0.0/16` e duas zonas de disponibilidade. As sub-redes públicas são `10.0.1.0/24` e `10.0.2.0/24`. As privadas são `10.0.11.0/24` e `10.0.12.0/24`. As rotas públicas usam um Internet Gateway. As sub-redes privadas usam um NAT Gateway para saída e abrigam os nós do Kubernetes e os serviços de dados relacionais e de cache. [Módulo de rede](infra/modules/network/main.tf).

![Mapa da VPC com quatro sub-redes](docs/evidencias/fase_04_aws/gravacao-final/04-vpc-mapa.jpg)

### Kubernetes e capacidade do cluster

O cluster `togglemaster-fase04` usa EKS com Kubernetes 1.35. O grupo gerenciado foi configurado para três instâncias `t3.medium`, com mínimo, máximo e quantidade desejada iguais a três. O console do EKS mostrou o cluster ativo e os três nós prontos para receber pods. [Visão do cluster EKS](docs/evidencias/fase_04_aws/gravacao-final/01-eks-cluster.jpg) · [Instâncias EC2 associadas](docs/evidencias/fase_04_aws/gravacao-final/03-ec2-instancias.jpg).

![Três nós em estado Ready no EKS](docs/evidencias/fase_04_aws/gravacao-final/02-eks-nos.jpg)

### Persistência, cache e mensageria

| Recurso | Configuração inicial |
| --- | --- |
| Amazon RDS | Três instâncias PostgreSQL 16 `db.t3.micro` em sub-redes privadas, com criptografia em repouso. [Instâncias no RDS](docs/evidencias/fase_04_aws/gravacao-final/06-rds-postgresql.jpg). |
| Amazon ElastiCache | Redis privado em uma instância `cache.t3.micro`, usado pelo serviço de avaliação. [Instância Redis](docs/evidencias/fase_04_aws/gravacao-final/07-redis.jpg). |
| Amazon SQS | Fila criptografada `togglemaster-fase04-events`, com *long polling* de 20 segundos, visibilidade de 60 segundos e fila de mensagens não processadas após cinco tentativas de recebimento. [Definição da fila](infra/modules/messaging/main.tf). |
| Amazon DynamoDB | Tabela `ToggleMasterFase04Analytics`, capacidade sob demanda, chave de partição `event_id` e recuperação pontual habilitada. [Definição da tabela](infra/modules/messaging/main.tf). |

![Eventos de avaliação gravados no DynamoDB](docs/evidencias/fase_04_aws/gravacao-final/08-dynamodb-eventos.jpg)

### Imagens, segredos e GitOps

As imagens são publicadas no ECR com tags imutáveis e varredura no envio. O fluxo DevSecOps roda lint, testes e análises de código, dependências e imagens antes da publicação pelo pipeline. Na consulta do console, a imagem do `analytics-service` apresentou 0 achados críticos, 15 altos, 16 médios e 4 baixos. [Workflow de validação](.github/workflows/phase4-local.yml) · [Resultado da varredura no ECR](docs/evidencias/fase_04_aws/gravacao-final/09-ecr-scan.jpg).

As configurações sensíveis são gravadas no AWS Secrets Manager sob o prefixo `togglemaster/fase04`. O External Secrets Operator sincroniza os valores para os Secrets consumidos pelos workloads no Kubernetes. [Metadados dos segredos no console](docs/evidencias/fase_04_aws/gravacao-final/10-secrets-manager.jpg).

O Argo CD sincroniza os manifests versionados por meio de um snapshot servido internamente. A aplicação raiz `fase04-aws-root` gerencia `monitoring`, `loki` e `togglemaster-aws`. A demonstração registrou as quatro aplicações como `Synced` e `Healthy`. [Manifests do Argo CD](cloud/argocd/) · [Árvore de recursos da aplicação](docs/evidencias/fase_04_aws/gravacao-final/12-argocd-recursos.jpg).

![Aplicações sincronizadas e saudáveis no Argo CD](docs/evidencias/fase_04_aws/gravacao-final/11-argocd-aplicacoes.jpg)

## Observabilidade e resposta a incidentes

O OpenTelemetry coleta a telemetria dos serviços. O Prometheus armazena as métricas apresentadas no Grafana, que acompanha volume de requisições, erros HTTP 5xx, latência p95 e uso de recursos. O Loki centraliza os logs. Os traces são enviados ao Tempo e, com a integração configurada, ao New Relic. [Dashboard com métricas e logs](docs/evidencias/fase_04_aws/gravacao-final/13-grafana-metricas-logs.jpg).

Na validação de ponta a ponta, o script conferiu a saúde das APIs, criou uma flag, verificou a avaliação `true` e confirmou que o consumidor gravou o evento no DynamoDB. O trace `7c387365c88b9e450f019bafd1faea0e` apresentou 11 spans dos cinco serviços no New Relic. [Resultado do teste de ponta a ponta](docs/evidencias/fase_04_aws/gravacao-final/14-e2e-pass.jpg).

![Trace distribuído com os cinco microsserviços no New Relic](docs/evidencias/fase_04_aws/gravacao-final/15-new-relic-trace.jpg)

O teste de incidente provocou erros controlados no `flag-service`. A regra `ToggleMasterHighErrorRate` dispara quando a taxa de HTTP 5xx, calculada sobre uma janela de um minuto, fica acima de 5% por 30 segundos. O Alertmanager encaminha o evento ao serviço de remediação, que notifica o PagerDuty e o Discord e solicita ao Kubernetes o reinício do deployment afetado. A ação tem intervalo mínimo de cinco minutos para evitar reinícios repetidos durante o mesmo incidente. [Subida de erros 5xx](docs/evidencias/fase_04_aws/gravacao-final/16-grafana-erros.jpg) · [Notificação no Discord](docs/evidencias/fase_04_aws/gravacao-final/18-discord-firing.jpg) · [Runbook](docs/FASE_04_RUNBOOK.md).

![Incidente nº 7 disparado no PagerDuty](docs/evidencias/fase_04_aws/gravacao-final/17-pagerduty-triggered.jpg)

O Kubernetes criou um novo pod e o teste confirmou que a API voltou a responder HTTP 200. O resultado registrou a recuperação e o aceite das notificações de resolução. [Novo pod em execução](docs/evidencias/fase_04_aws/gravacao-final/19-troca-do-pod.jpg) · [Resultado da recuperação](docs/evidencias/fase_04_aws/gravacao-final/20-recuperacao-pass.jpg).

![Histórico do alerta e redução dos erros HTTP 5xx](docs/evidencias/fase_04_aws/gravacao-final/21-grafana-firing.jpg)

## Como reproduzir

### 1. Prepare a máquina e clone o projeto

Use Linux ou Ubuntu no WSL 2. Instale Git, Make, Docker, Kind, kubectl, Helm, Terraform 1.13 ou superior e Python 3.11 ou superior com `venv`. No Windows com Docker Desktop, habilite a integração com a distribuição WSL. O exemplo reserva 4 CPUs e 8 GB de memória para o ambiente local.

```bash
git clone --branch fase-04-aws https://github.com/amandafo/POS_FIAP_FASE_04.git togglemaster-fase04
cd togglemaster-fase04
python3 -m venv .local/venv
source .local/venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .local.env.example .local.env
```

O repositório exige acesso pelo GitHub. Para a execução local, as chaves de New Relic, PagerDuty e Discord são opcionais. Preencha o arquivo `.local.env` com suas próprias chaves caso queira validar as integrações externas. O arquivo é ignorado pelo Git. [Configuração das integrações](docs/FASE_04_INTEGRACOES.md).

### 2. Suba o ambiente local e rode os testes

O Kind executa PostgreSQL, Redis, ElasticMQ e DynamoDB Local junto com os cinco serviços, o Argo CD e a stack de observabilidade. Na primeira execução, o download e a construção das imagens podem levar alguns minutos.

```bash
make phase4-up
make phase4-status
kubectl -n argocd wait --for=jsonpath='{.status.sync.status}'=Synced application/fase04-root --timeout=300s
kubectl -n argocd wait --for=jsonpath='{.status.health.status}'=Healthy application/togglemaster-local --timeout=300s
make phase4-init
make phase4-open
make phase4-e2e
```

| Interface | Endereço local |
| --- | --- |
| Argo CD | [http://127.0.0.1:8080](http://127.0.0.1:8080) |
| Grafana | [http://127.0.0.1:3000](http://127.0.0.1:3000) |
| Prometheus | [http://127.0.0.1:9090](http://127.0.0.1:9090) |
| Alertmanager | [http://127.0.0.1:9093](http://127.0.0.1:9093) |

Entre no Grafana com o usuário `admin` e a senha `GRAFANA_PASSWORD` de `.local/secrets.env`. Para o Argo CD, use `admin` e consulte a senha inicial com o comando abaixo.

```bash
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d
```

Para demonstrar a remediação, deixe Grafana e Alertmanager abertos e execute os dois comandos abaixo. O primeiro injeta a falha e verifica a recuperação. O segundo confirma que o fluxo de avaliação voltou a funcionar.

```bash
make phase4-incident
make phase4-e2e
```

Use `make phase4-pause` para pausar o ambiente e `make phase4-resume` para retomá-lo. As verificações de código e configuração podem ser executadas com `make phase4-check`. [Casos de teste e resultados esperados](docs/FASE_04_TESTES.md).

### 3. Reproduza o cenário na AWS

Além dos requisitos locais, use AWS CLI v2 e uma sessão AWS Academy com permissões para provisionar os recursos. Salve as três credenciais temporárias da AWS CLI em `credentials_aws_academy.txt`, que é ignorado pelo Git. Ajuste `PHASE4_AWS_ACCOUNT_ID` e a variável Terraform `expected_account_id` para a conta utilizada. Configure também as chaves externas em `.local.env` para validar as três integrações.

Valide a sessão com `make aws-preflight`. No primeiro deploy, siga a sequência do guia para criar o backend S3, aplicar o Terraform, instalar a plataforma, publicar as imagens, inicializar os bancos e sincronizar o Argo CD. Para um cluster já provisionado, renove as credenciais e execute `make aws-resume`. [Guia de instalação e operação na AWS](docs/FASE_04_AWS.md).

Após a sincronização, execute `make aws-open` para abrir os túneis locais e `make aws-validate` para testar as APIs, a gravação do evento, o disparo dos alertas e a recuperação. O teste provoca uma falha temporária no laboratório. As saídas da validação ficam em `.local/aws/evidence/`.

| Interface | Endereço via túnel do EKS |
| --- | --- |
| Argo CD | [http://127.0.0.1:18080](http://127.0.0.1:18080) |
| Grafana | [http://127.0.0.1:23000](http://127.0.0.1:23000) |
| Prometheus | [http://127.0.0.1:19090](http://127.0.0.1:19090) |
| Alertmanager | [http://127.0.0.1:19093](http://127.0.0.1:19093) |
