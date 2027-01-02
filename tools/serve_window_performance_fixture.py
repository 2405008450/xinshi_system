"""隔离性能验收：原生 HTTP 提供生产资源和模拟接口，不连接数据库。"""
import argparse,json,sys
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from verify_module_open_budget_ui import mock_data

ROOT=Path(__file__).resolve().parents[1]
class Handler(SimpleHTTPRequestHandler):
 protocol_version='HTTP/1.1'
 disable_nagle_algorithm=True
 def handle(self):
  try:super().handle()
  except (ConnectionResetError,BrokenPipeError):pass
 def log_message(self,*args):pass
 def list_directory(self,path):self.send_error(404);return None
 def json_response(self,value):
  body=json.dumps(value,ensure_ascii=False).encode('utf-8')
  self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8')
  self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)
 def api(self):
  url=urlparse(self.path)
  if url.path in ['/__window_performance_fixture__','/api/__window_performance_fixture__']:self.json_response({'isolated':True,'version':1});return True
  if url.path.startswith('/api/'):
   size=int(self.headers.get('Content-Length','0'))
   if size:self.rfile.read(size)
   self.json_response(mock_data(url.path,self.command,parse_qs(url.query)));return True
  return False
 def do_GET(self):
  if not self.api():super().do_GET()
 def do_POST(self):
  if not self.api():self.send_error(404)
 do_PUT=do_POST
 do_PATCH=do_POST
 do_DELETE=do_POST

if __name__=='__main__':
 sys.stdout.reconfigure(encoding='utf-8')
 parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=9042);args=parser.parse_args()
 directory=ROOT/'tmp/window-performance-dist'
 if not (directory/'.vite/manifest.json').exists():raise SystemExit('请先生成隔离生产构建')
 server=ThreadingHTTPServer(('127.0.0.1',args.port),partial(Handler,directory=str(directory)))
 print(f'Isolated performance fixture: http://127.0.0.1:{args.port}; no database connection',flush=True)
 try:server.serve_forever()
 finally:server.server_close()
