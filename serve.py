"""Query API.  python serve.py  then open
http://127.0.0.1:8000/count?diagnosis=44054006&drug=metformin"""
import argparse, json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qsl
from pipeline.query import count_patients, research_question

ap = argparse.ArgumentParser()
ap.add_argument("--db", default="output/clean.duckdb")
ap.add_argument("--port", type=int, default=8000)
a = ap.parse_args()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        try:
            if url.path == "/count":
                code, body = 200, count_patients(a.db, **dict(parse_qsl(url.query, keep_blank_values=True)))
            elif url.path == "/research-question":
                code, body = 200, research_question(a.db)
            else:
                code, body = 404, {"error": "use /count or /research-question"}
        except ValueError as e:
            code, body = 400, {"error": str(e)}
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())


ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()
