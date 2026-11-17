"""Local API, queue, persistence and correlated tracing acceptance check."""
import json
import subprocess
import time
import urllib.request
import uuid
from pathlib import Path

def call(port, path, data=None):
    body=json.dumps(data).encode() if data else None
    req=urllib.request.Request(f'http://127.0.0.1:{port}{path}',data=body,headers={'Content-Type':'application/json','Authorization':'Bearer tm_key_dev_service'})
    with urllib.request.urlopen(req,timeout=10) as r:
        return json.load(r),r.headers.get('X-Trace-ID')

flag='phase4-'+uuid.uuid4().hex[:10]
for port in range(8001,8006):
    assert call(port,'/health')[0]['status']=='ok'
call(8001,'/validate')
call(8002,'/flags',{'name':flag,'is_enabled':True})
call(8003,'/rules',{'flag_name':flag,'is_enabled':True,'rules':{'type':'PERCENTAGE','value':100}})
decision,tid=call(8004,f'/evaluate?user_id=phase4-user&flag_name={flag}')
assert decision['result'] is True,decision
assert tid and tid!='0'*32,tid
code='import boto3,json; d=boto3.client("dynamodb",region_name="us-east-1",endpoint_url="http://dynamodb:8000"); print(json.dumps(d.scan(TableName="ToggleMasterAnalytics")["Items"]))'
for _ in range(30):
    result=subprocess.run(['kubectl','-n','togglemaster','exec','deployment/analytics-service','--','python','-c',code],check=True,capture_output=True,text=True)
    events=json.loads(result.stdout)
    matching=[x for x in events if x['flag_name']['S']==flag]
    if matching: break
    time.sleep(2)
else: raise AssertionError('Evento não chegou ao DynamoDB')
assert matching[0]['trace_id']['S']==tid,matching
result={'status':'PASS','flag':flag,'trace_id':tid,'event':matching[0]}
Path('.local/evidence/e2e.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
# Backend export is asynchronous. Verify the same trace includes all 5 services.
for _ in range(45):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:3200/api/traces/{tid}') as r: trace=json.load(r)
        names=set()
        for batch in trace.get('batches',[]):
            for attr in batch.get('resource',{}).get('attributes',[]):
                if attr['key']=='service.name': names.add(attr['value']['stringValue'])
        if len(names)>=5: break
    except Exception:
        pass
    time.sleep(2)
else: raise AssertionError(f'Trace incompleto no Tempo: {names if "names" in locals() else "não encontrado"}')
Path('.local/evidence/trace.json').write_text(json.dumps(trace,indent=2))
print('Trace distribuído confirmado: '+', '.join(sorted(names)))
