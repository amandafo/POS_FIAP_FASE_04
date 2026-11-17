"""Capture real local dashboard and backend evidence, with no credentials in output."""
import asyncio
import json
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.async_api import async_playwright

OUT=Path('.local/evidence')
OUT.mkdir(exist_ok=True,parents=True)

def get(url):
    with urllib.request.urlopen(url,timeout=15) as r: return json.load(r)

def query(expr):
    return get('http://localhost:9090/api/v1/query?'+urllib.parse.urlencode({'query':expr}))

async def capture():
    metrics=query('sum by(service_name) (app_http_requests_total)')
    assert metrics['data']['result'],'Sem métricas de aplicação'
    OUT.joinpath('metrics.json').write_text(json.dumps(metrics,indent=2))
    logs=get('http://localhost:3100/loki/api/v1/query_range?'+urllib.parse.urlencode({'query':'{k8s_namespace_name="togglemaster"}','limit':20}))
    assert logs['data']['result'],'Sem logs no Loki'
    OUT.joinpath('logs.json').write_text(json.dumps(logs,indent=2))
    secrets=dict(line.split('=',1) for line in Path('.local/secrets.env').read_text().splitlines())
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        page=await browser.new_page(viewport={'width':1600,'height':1200},device_scale_factor=1)
        await page.goto('http://localhost:3000/login',wait_until='domcontentloaded')
        await page.locator('input[name="user"]').fill('admin')
        await page.locator('input[name="password"]').fill(secrets['GRAFANA_PASSWORD'])
        await page.get_by_role('button',name='Log in',exact=True).click()
        await page.wait_for_url(lambda url:'/login' not in url,timeout=30000)
        await page.goto('http://localhost:3000/d/togglemaster-fase04?orgId=1&from=now-2m&to=now',wait_until='domcontentloaded')
        await page.get_by_text('Requisições por segundo',exact=True).first.wait_for(timeout=45000)
        await page.wait_for_timeout(10000)
        await page.screenshot(path=str(OUT/'grafana.png'),full_page=True)
        e2e=json.loads(OUT.joinpath('e2e.json').read_text())
        panes={'a':{'datasource':'tempo','queries':[{'refId':'A','queryType':'traceId','query':e2e['trace_id']}],'range':{'from':'now-1h','to':'now'}}}
        await page.goto('http://localhost:3000/explore?'+urllib.parse.urlencode({'schemaVersion':1,'panes':json.dumps(panes),'orgId':1}),wait_until='domcontentloaded')
        await page.get_by_text('analytics-service',exact=False).first.wait_for(timeout=45000)
        await page.wait_for_timeout(3000)
        await page.screenshot(path=str(OUT/'trace-local.png'),full_page=True)
        await browser.close()
    print('Evidências reais de métricas, logs e Grafana capturadas em .local/evidence/.')

asyncio.run(capture())
