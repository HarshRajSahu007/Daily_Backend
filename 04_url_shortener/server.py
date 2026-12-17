import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from shortener.models import AliastakenError, ExpiredError, InvalidInputError, NotFoundError, PermissionDeniedError
from shortener.service import URLShortener

PORT = 8000
svc = URLShortener(base_url=f"http://localhost:{PORT}")
STATUS = {InvalidInputError: 400, PermissionDeniedError: 403, NotFoundError: 404,
          AliastakenError: 409, ExpiredError: 410}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body=None, headers=None):
        self.send_response(status)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        data = json.dumps(body).encode() if body is not None else b""
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _error(self, e):
        self._send(STATUS.get(type(e), 500), {"error": str(e)})

    def do_POST(self):
        if self.path != "/shorten":
            return self._send(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            link = svc.shorten(body.get("url"), self.headers.get("X-User", "anonymous"),
                               alias=body.get("alias"))
            self._send(201, {"short_url": svc.short_url(link.code), "code": link.code})
        except json.JSONDecodeError:
            self._send(400, {"error": "body must be JSON"})
        except Exception as e:
            self._error(e)

    def do_GET(self):
        code = self.path.lstrip("/")
        if not code:
            return self._send(200, {"hello": "POST /shorten to make a link"})
        try:
            # 302 = temporary redirect: browsers ask us again every time,
            # so click stats stay correct (301 would be cached by the browser)
            self._send(302, headers={"Location": svc.resolve(code)})
        except Exception as e:
            self._error(e)


if __name__ == "__main__":
    print(f"listening on http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()