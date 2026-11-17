"""Read-only checks against configured accounts. Never infer success from keys."""
import json
import os
import re
import urllib.request
from pathlib import Path

results=[]
def fetch(url,headers=None,body=None):
    req=urllib.request.Request(url,data=json.dumps(body).encode() if body else None,headers=headers or {})
    with urllib.request.urlopen(req,timeout=25) as r:return json.load(r)
def run(name,required,fn):
    if not all(os.getenv(k) for k in required):
        results.append(dict(requirement=name,status='PENDING',detail='Configurar: '+', '.join(required)))
        return
    try:
        fn()
        results.append(dict(requirement=name,status='PASS',detail='Dados reais consultados na API externa'))
    except Exception as exc:
        # Exception text can contain a credential-bearing webhook URL.
        results.append(dict(requirement=name,status='FAIL',detail=type(exc).__name__+'; consulte a configuração sem expor credenciais'))

def apm():
    account=int(os.environ['NEW_RELIC_ACCOUNT_ID'])
    tid=json.loads(Path('.local/evidence/e2e.json').read_text())['trace_id']
    assert re.fullmatch('[0-9a-f]{32}',tid)
    nrql=f"SELECT uniques(`service.name`) AS services FROM Span WHERE `trace.id` = '{tid}' SINCE 1 hour ago"
    query='{actor{account(id:'+str(account)+'){nrql(query:'+json.dumps(nrql)+'){results}}}}'
    data=fetch(os.getenv('NEW_RELIC_GRAPHQL_ENDPOINT','https://api.newrelic.com/graphql'),{'Content-Type':'application/json','API-Key':os.environ['NEW_RELIC_USER_API_KEY']},{'query':query})
    services=data['data']['actor']['account']['nrql']['results'][0]['services']
    assert {'auth-service','flag-service','targeting-service','evaluation-service','analytics-service'}<=set(services)

def pagerduty():
    incident=os.environ['PAGERDUTY_INCIDENT_ID']
    assert re.fullmatch('[A-Z0-9]+',incident)
    headers={'Authorization':'Token token='+os.environ['PAGERDUTY_API_TOKEN'],'Accept':'application/vnd.pagerduty+json;version=2'}
    data=fetch('https://api.pagerduty.com/incidents/'+incident,headers)['incident']
    assert data['status'] in ('triggered','acknowledged','resolved')
    alert_data=fetch('https://api.pagerduty.com/incidents/'+incident+'/alerts',headers)['alerts']
    local=json.loads(Path('.local/evidence/alert-firing.json').read_text())
    keys={a['fingerprint'] for a in local if a['labels'].get('alertname')=='ToggleMasterHighErrorRate'}
    assert any(a.get('alert_key') in keys for a in alert_data)

def discord():
    mid=os.environ['DISCORD_MESSAGE_ID']
    assert mid.isdigit()
    webhook=os.environ['DISCORD_WEBHOOK_URL'].split('?')[0].rstrip('/')
    assert webhook.startswith('https://discord.com/api/webhooks/')
    data=fetch(webhook+'/messages/'+mid)
    assert 'FIRING' in data['content'] and 'flag-service' in data['content']

run('New Relic - trace dos cinco serviços',['NEW_RELIC_ACCOUNT_ID','NEW_RELIC_USER_API_KEY'],apm)
run('PagerDuty - incidente correlacionado ao alerta',['PAGERDUTY_INCIDENT_ID','PAGERDUTY_API_TOKEN'],pagerduty)
run('Discord - notificação real',['DISCORD_WEBHOOK_URL','DISCORD_MESSAGE_ID'],discord)
results.append(dict(requirement='Service Map e prints externos',status='PENDING',detail='Confirmar mapa de dependências e capturar telas reais; ver roteiro'))
Path('.local/evidence/external-audit.json').write_text(json.dumps(results,indent=2,ensure_ascii=False))
for x in results: print(f"[{x['status']}] {x['requirement']}: {x['detail']}")
raise SystemExit(1 if any(x['status']=='FAIL' for x in results) else (2 if any(x['status']=='PENDING' for x in results) else 0))
