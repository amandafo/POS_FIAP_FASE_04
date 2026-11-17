"""Read-only smart Git HTTP transport for ArgoCD in a private local cluster."""
import os
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


class GitHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.respond()

    def do_POST(self):
        self.respond()

    def respond(self):
        url = urlsplit(self.path)
        if not url.path.startswith('/fase04.git/') or 'git-receive-pack' in self.path:
            self.send_error(403)
            return
        size = int(self.headers.get('Content-Length', '0'))
        env = dict(os.environ, GIT_PROJECT_ROOT='/git', GIT_HTTP_EXPORT_ALL='1', PATH_INFO=url.path, QUERY_STRING=url.query, REQUEST_METHOD=self.command, CONTENT_TYPE=self.headers.get('Content-Type', ''), CONTENT_LENGTH=str(size))
        data = subprocess.run(['/usr/lib/git-core/git-http-backend'], input=self.rfile.read(size), capture_output=True, env=env, check=True).stdout
        headers, body = data.split(b'\r\n\r\n', 1)
        self.send_response(200)
        for line in headers.split(b'\r\n'):
            key, value = line.decode().split(':', 1)
            self.send_header(key.strip(), value.strip())
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


ThreadingHTTPServer(('0.0.0.0', 8080), GitHandler).serve_forever()
