import json
import urllib.request


def call(port, path, data=None):
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(
        f'http://127.0.0.1:{port}{path}', data=body,
        headers={'Content-Type': 'application/json', 'Authorization': 'Bearer tm_key_dev_service'},
    )
    with urllib.request.urlopen(req, timeout=10) as response:
        return json.load(response), response.headers.get('X-Trace-ID')
