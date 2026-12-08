# Execucao da fase 4 na AWS

## Escopo e controle

Pasta: `/home/matheus/fiap/fase_04`. Branch local: `fase-04-aws`.
Conta de laboratorio validada: `027841727219`, regiao `us-east-1`.
A conta pessoal nao esta em uso. Nenhum push para GitHub foi realizado.

O usuario autorizou executar a meta e usar os dois resets gratuitos e os creditos
Codex disponiveis conforme necessario. Isso nao autoriza compras de novos creditos.
O usuario excluiu o Discord dos criterios de conclusao desta meta em 08/12/2026;
a notificacao ChatOps continua sendo requisito do enunciado para a entrega final.

## Infraestrutura

`infra-aws/` e uma raiz Terraform independente. Reaproveita modulos em `infra/modules/`,
com nomes de recursos e segredos `fase04`. O backend S3 usa chave
`fase-04/lab/terraform.tfstate`, versionamento, criptografia e bloqueio publico.
Nao usa o state da fase 3. O provider restringe a execucao a conta esperada.

EKS 1.35 foi confirmado pela API AWS como STANDARD_SUPPORT em 08/12/2026.
Tres nos t3.medium evitam saturar memoria e o limite de pods da instancia com
VPC CNI, agentes, aplicacoes e observabilidade. Ha tres RDS PostgreSQL privados,
Redis privado, SQS/DLQ, DynamoDB, Secrets Manager e sete repositorios ECR.

ArgoCD 10.18.0, External Secrets 2.15.0 e Metrics Server 3.13.0 sao charts fixados.
Prometheus/Grafana (kube-prometheus-stack 93.3.1) e Loki 7.6.0 entram por GitOps.
As imagens das aplicacoes possuem tags derivadas do conteudo e ECR imutavel.

O Git privado e servido dentro do EKS por uma imagem contendo o snapshot do
repositorio sem arquivos ignorados. A atualizacao e feita por `make aws-sync`.
O commit fica no Git local e a imagem no ECR; nenhuma publicacao no GitHub e exigida
para esta validacao. O servidor oferece somente leitura via ClusterIP.

Prometheus, Loki e Tempo usam armazenamento efemero de laboratorio nesta etapa.
Recriar seus pods pode perder o historico. Os dados de negocio permanecem nos
servicos gerenciados. Capturar evidencias antes de encerrar ou recriar a stack.

## Consumo estimado

Precos publicos consultados em 08/12/2026: EKS em suporte padrao US$0,10/h;
EC2 t3.medium Linux Virginia US$0,0416/h por no; NAT Gateway a partir de US$0,045/h
mais dados. Esses tres itens somam aproximadamente US$0,2698/h com tres nos.
RDS, Redis, discos, IPv4, segredos e transferencia sao adicionais.
Reserva de planejamento: aproximadamente US$0,40–0,60/h para toda a stack pequena,
dependendo dos dados transferidos e do preco regional dos demais servicos.
Isso nao e medicao da fatura nem verificacao do saldo do laboratorio.

Fontes: [EKS](https://aws.amazon.com/eks/pricing/),
[EC2 T3](https://aws.amazon.com/ec2/instance-types/t3/),
[VPC](https://aws.amazon.com/vpc/pricing/).
O laboratorio negou `servicequotas:GetServiceQuota`; as cotas nao foram presumidas
como ilimitadas. Permissoes de criacao sao comprovadas pelos resultados Terraform.

## Passo a passo de reproducao

Execute no terminal Ubuntu/WSL:

```bash
cd /home/matheus/fiap/fase_04
make aws-preflight
```

Copie as tres credenciais temporarias para `credentials_aws_academy.txt` quando a
sessao do laboratorio for renovada. O arquivo e ignorado pelo Git. Nao inclua a
chave RSA: ela nao e necessaria para os comandos AWS/EKS deste projeto.

Para uma primeira instalacao, ja preparada nesta execucao:

```bash
cp infra-aws/terraform.tfvars.example infra-aws/fase04.auto.tfvars
bash scripts/aws/bootstrap-state.sh
source scripts/aws/common.sh
assert_account
terraform -chdir=infra-aws plan -out=../.local/aws/base.tfplan
terraform -chdir=infra-aws apply ../.local/aws/base.tfplan
make aws-platform
make aws-build
make aws-security
bash scripts/aws/push.sh
make aws-secrets
make aws-init
make aws-sync
```

Nao execute o gerador `scaffold-infra.py` sobre uma configuracao ja ajustada:
ele serve a criacao inicial e sobrescreve os arquivos da raiz Terraform.
`make aws-secrets` sincroniza as credenciais temporarias e os segredos de integracoes;
depois da renovacao, reinicie evaluation-service e analytics-service para que leiam
os novos valores de ambiente, usando o contexto AWS validado.

## Validacao

```bash
make aws-check
make aws-open
make aws-validate
```

`aws-check` verifica Terraform, YAML, sintaxe, lint e testes do receiver.
Os testes das aplicacoes e verificacoes DevSecOps sao os mesmos da pipeline local.
`make aws-pipeline` executa os gates, publica as imagens aprovadas no ECR e atualiza
o snapshot privado usado pelo ArgoCD. O gate compara a lista exata de imagens antes
de permitir a publicacao. A pipeline GitHub foi preparada; sua execucao remota
depende da publicacao posterior autorizada pelo usuario.
`aws-validate` testa APIs, SQS/DynamoDB reais, tracing, alerta e recuperacao.
Ele injeta uma falha temporaria no flag-service: use no laboratorio do projeto.
Resultado e evidencias ficam em `.local/aws/evidence/`, separados da execucao Kind.
Retorno 0 significa verificacoes implementadas aprovadas; 1 indica falha;
2 indica evidencia obrigatoria pendente. Leia `audit.json`, sem tratar PENDING como PASS.

Interfaces abertas somente em 127.0.0.1:

| Interface | Endereco |
|---|---|
| APIs | portas 18001 a 18005 |
| Grafana | http://127.0.0.1:23000 |
| ArgoCD | http://127.0.0.1:18080 |
| Prometheus | http://127.0.0.1:19090 |
| Alertmanager | http://127.0.0.1:19093 |
| Tempo | http://127.0.0.1:23200 |

A senha Grafana esta no arquivo privado `.local/aws/secrets.env`.
O kubeconfig AWS e independente: `.local/aws/kubeconfig`.

Para habilitar o APM, preencha `NEW_RELIC_LICENSE_KEY` em `.local.env` e escolha
`NEW_RELIC_OTLP_ENDPOINT` conforme a regiao da conta. Execute `make aws-secrets`
e, no contexto validado por `source scripts/aws/common.sh; assert_cluster`,
execute `kubectl -n observability rollout restart deployment/otel-collector`.
Aguarde o rollout, abra as portas e gere um novo E2E. Pesquise seu trace ID no
New Relic e capture o trace e o Service Map. Com `NEW_RELIC_ACCOUNT_ID` e
`NEW_RELIC_USER_API_KEY`, `bash scripts/aws/apm-check.sh` tambem consulta os
cinco servicos daquele trace pelo NerdGraph.

Para testar o Discord, salve a URL de um webhook do canal de teste em
`DISCORD_WEBHOOK_URL` no `.local.env`. No contexto AWS validado, execute
`make aws-secrets`, reinicie `deployment/self-healing` no namespace
`observability`, aguarde o rollout e execute `make aws-open`. O comando
`.local/venv/bin/python scripts/aws/incident.py --require-discord` injeta a falha
controlada e exige que o Discord aceite as notificações de abertura e resolução.
As evidências ficam em `.local/aws/evidence/discord-incident/`. No canal,
confira as mensagens `[FIRING]` e `[RESOLVED]` do `flag-service` e capture
uma imagem sem mostrar a URL do webhook.

Para fechar a matriz com um novo E2E e a prova de incidente já registrada,
execute `.local/venv/bin/python scripts/aws/audit.py --recorded-incident` no
contexto AWS. Esse modo revalida a correlação do alerta, os logs da automação
e a troca de pod da execução anterior, com a data original na matriz.
Depois de reiniciar o computador ou renovar a sessao Academy, `make aws-resume`
valida a conta e o cluster existente, renova os Secrets, reinicia somente os
dois consumidores das credenciais temporarias, reabre as portas e executa E2E.
Ele nao cria um cluster substituto se o laboratorio tiver sido apagado.

## Encerramento

Antes de destruir, exporte os prints e relatorios e confira o contexto/conta.
O comando abaixo elimina os dados RDS/DynamoDB deste laboratorio, sem snapshot final:

```bash
source scripts/aws/common.sh
assert_cluster
terraform -chdir=infra-aws plan -destroy -var=install_platform=true -out=../.local/aws/destroy.tfplan
# Revise o plano antes de executar a destruicao solicitada pelo responsavel.
terraform -chdir=infra-aws apply ../.local/aws/destroy.tfplan
```

ECR com imagens pode exigir limpeza previa; nao force a exclusao sem revisar.
O bucket de state versionado permanece para auditoria e recuperacao e nao pertence
ao conjunto gerenciado por essa raiz. O encerramento do laboratorio pode interromper
nos, mas nao substitui a conferencia dos recursos que continuam cobrados.
