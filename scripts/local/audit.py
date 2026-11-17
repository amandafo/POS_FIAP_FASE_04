"""Acceptance audit. PASS is evidence-based; external requirements remain PENDING."""
import argparse
import json
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

parser=argparse.ArgumentParser()
parser.add_argument('--require-external',action='store_true',help='Fail if mandatory external evidence has not been supplied')
args=parser.parse_args()
results=[]
def check(name,fn):
    try:
        detail=fn()
        results.append(dict(requirement=name,status='PASS',detail=detail))
    except Exception as exc:
        results.append(dict(requirement=name,status='FAIL',detail=str(exc)))
def k(*parts): return json.loads(subprocess.check_output(['kubectl',*parts,'-o','json'],text=True))
def fetch(url):
    with urllib.request.urlopen(url,timeout=15) as r:return json.load(r)
def must(condition,message):
    if not condition:raise AssertionError(message)
    return message
def applications():
    apps=k('-n','argocd','get','applications')['items']
    required={'fase04-root','togglemaster-local','monitoring','loki','metrics-server'}
    actual={a['metadata']['name'] for a in apps if a['status'].get('sync',{}).get('status')=='Synced' and a['status'].get('health',{}).get('status')=='Healthy'}
    return must(required<=actual,'Applications Synced/Healthy: '+', '.join(sorted(actual)))
def deployments():
    items=k('-n','togglemaster','get','deployments')['items']
    names={x['metadata']['name'] for x in items if x.get('status',{}).get('availableReplicas',0)>=1}
    return must({'auth-service','flag-service','targeting-service','evaluation-service','analytics-service','postgres','redis','sqs','dynamodb'}<=names,'Cinco serviços e quatro dependências disponíveis')
def iaC():
    r=subprocess.run(['terraform','-chdir=infra-local','plan','-detailed-exitcode','-no-color'],capture_output=True,text=True)
    return must(r.returncode==0,'Terraform local: No changes (exit code '+str(r.returncode)+')')
def metrics():
    query='sum by(service_name) (app_http_requests_total)'
    data=fetch('http://localhost:9090/api/v1/query?'+urllib.parse.urlencode({'query':query}))['data']['result']
    names={x['metric']['service_name'] for x in data}
    return must({'auth-service','flag-service','targeting-service','evaluation-service'}<=names,'Métricas HTTP recebidas pelo Collector e consultáveis no Prometheus: '+', '.join(sorted(names)))
def logs():
    data=fetch('http://localhost:3100/loki/api/v1/query_range?'+urllib.parse.urlencode({'query':'{k8s_namespace_name="togglemaster"}','limit':5}))['data']['result']
    return must(bool(data),'Logs reais dos contêineres consultáveis no Loki')
def latency():
    query='count by(le) (app_http_duration_seconds_bucket)'
    data=fetch('http://localhost:9090/api/v1/query?'+urllib.parse.urlencode({'query':query}))['data']['result']
    boundaries={x['metric']['le'] for x in data}
    return must({'0.001','0.005','0.01','0.025'}<=boundaries,'Buckets de latência em segundos confirmados, incluindo resolução abaixo de 1 segundo')
def tracing():
    data=json.loads(Path('.local/evidence/trace.json').read_text())
    names={a['value']['stringValue'] for b in data['batches'] for a in b.get('resource',{}).get('attributes',[]) if a['key']=='service.name'}
    return must({'auth-service','flag-service','targeting-service','evaluation-service','analytics-service'}<=names,'Trace distribuído: '+', '.join(sorted(names)))
def incident():
    alerts=json.loads(Path('.local/evidence/alert-firing.json').read_text())
    firing=any(x['labels'].get('alertname')=='ToggleMasterHighErrorRate' and x['status']['state']=='active' for x in alerts)
    log=Path('.local/evidence/self-healing.log').read_text()
    recovered=Path('.local/evidence/incident.txt').read_text()
    return must(firing and 'rollout_restart' in log and 'API recuperada' in recovered,'Alerta Firing, ação automática e substituição de pod comprovados')
def dashboard():
    data=json.loads(Path('local/dashboards/togglemaster.json').read_text())
    return must(len(data['panels'])>=7 and Path('.local/evidence/grafana.png').exists(),'Dashboard customizado provisionado, consultado e capturado')
def rbac():
    role=k('-n','togglemaster','get','role','restart-flag-service')
    rule=role['rules'][0]
    return must(rule['resourceNames']==['flag-service'] and set(rule['verbs'])=={'get','patch'},'RBAC limita a correção ao Deployment flag-service')

for title,fn in [('IaC local',iaC),('GitOps e Helm',applications),('Base cumulativa',deployments),('Métricas via OTel',metrics),('Latência em segundos',latency),('Logs via OTel',logs),('Dashboard Grafana',dashboard),('Traces nos cinco serviços',tracing),('Alerta e self-healing',incident),('Privilégios da automação',rbac)]:check(title,fn)
for title,detail in [('APM comercial','Configurar New Relic e capturar trace e Service Map reais.'),('PagerDuty e ChatOps','Configurar contas e comprovar abertura/resolução de incidente e mensagem Discord.'),('Critério de nuvem','Kind não comprova EKS/GKE/AKS. Obter aceite acadêmico ou executar em cluster gerenciado.'),('Publicação e vídeo','GitHub e vídeo de 10 minutos aguardam publicação/gravação autorizadas.')]:
    results.append(dict(requirement=title,status='PENDING',detail=detail))
Path('.local/evidence/audit.json').write_text(json.dumps(results,indent=2,ensure_ascii=False))
for x in results: print(f"[{x['status']}] {x['requirement']}: {x['detail']}")
raise SystemExit(1 if any(x['status']=='FAIL' or (args.require_external and x['status']=='PENDING') for x in results) else 0)
