"""Loopback-only HTTPS fetch bridge for Termux JVM TLS incompatibility. TLS stays verified."""
import http.server,pathlib,subprocess,threading,hashlib,urllib.parse
CACHE=pathlib.Path(__file__).resolve().parents[2]/'build/termux/maven-cache';CACHE.mkdir(parents=True,exist_ok=True)
BASE={'google':'https://dl.google.com/dl/android/maven2/','central':'https://repo.maven.apache.org/maven2/','jitpack':'https://jitpack.io/'}
locks={};guard=threading.Lock()
class Handler(http.server.BaseHTTPRequestHandler):
 def do_HEAD(self):self.fetch(False)
 def do_GET(self):self.fetch(True)
 def log_message(self,*a):pass
 def fetch(self,body):
  route,_,path=self.path.lstrip('/').partition('/')
  if route not in BASE or '..' in path or '?' in path:self.send_error(400);return
  url=BASE[route]+path;key=hashlib.sha256(url.encode()).hexdigest();dest=CACHE/key
  with guard:lock=locks.setdefault(key,threading.Lock())
  with lock:
   if not dest.exists():
    temp=dest.with_suffix('.part')
    r=subprocess.run(['curl','-sS','-L','--retry','3','--retry-all-errors','--connect-timeout','15','--max-time','180','-w','%{http_code}','-o',str(temp),url],capture_output=True)
    if r.returncode or r.stdout.strip()!=b'200':
     temp.unlink(missing_ok=True);self.send_error(404 if r.stdout.strip()==b'404' else 502);return
    temp.replace(dest)
  self.send_response(200);self.send_header('Content-Length',str(dest.stat().st_size));self.end_headers()
  if body:
   try:
    with dest.open('rb') as f:
     while chunk:=f.read(65536):self.wfile.write(chunk)
   except (BrokenPipeError,ConnectionResetError):pass
http.server.ThreadingHTTPServer(('127.0.0.1',18744),Handler).serve_forever()
