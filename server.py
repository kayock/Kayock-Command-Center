from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.request import urlopen, Request
from urllib.parse import urlsplit
import json,time,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
CONFIG=json.loads((ROOT/'config.json').read_text(encoding='utf-8'))
def sanitize(x):
    f=x.get('fleet',{})
    machines=[]
    for m in f.get('machines',[]):
        s=m.get('summary') or {}
        machines.append({'name':m.get('name'),'host':m.get('host'),'port':m.get('port'),'online':m.get('online') is True,'last_seen':m.get('last_seen'),'cpu':s.get('cpu_percent'),'ram':s.get('memory_percent'),'gpu':s.get('gpu_percent'),'vram_used':s.get('gpu_vram_used'),'vram_total':s.get('gpu_vram_total'),'os':s.get('os_name')})
    models=[{k:m.get(k) for k in ('machine_name','name','model','status','ready')} for m in f.get('ai_inventory',[])]
    return {'ok':True,'source':'Fleet Monitor /metrics','sample_time':x.get('ts'),'received_at':time.time(),'machines':machines,'models':models,'poll_error':f.get('poll_error')}
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(ROOT),**kwargs)
    def do_POST(self):
        if urlsplit(self.path).path != '/api/speech':
            self.send_error(404);return
        # Reject cross-origin requests and bound the fixed local voice endpoint.
        origin=self.headers.get('Origin')
        if origin and urlsplit(origin).netloc != self.headers.get('Host'):
            self.send_error(403);return
        try:
            if self.headers.get_content_type()!='application/json': raise ValueError()
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=8192: raise ValueError()
            data=json.loads(self.rfile.read(n))
            text=data.get('text')
            if not isinstance(text,str) or not 0<len(text.strip())<=1000: raise ValueError()
        except Exception:
            self.send_error(400);return
        try:
            body=json.dumps({'model':'tts-1','input':text,'voice':'federation_computer','response_format':'wav','speed':1}).encode()
            req=Request('http://10.0.0.45:8768/v1/audio/speech',data=body,headers={'Content-Type':'application/json'},method='POST')
            with urlopen(req,timeout=35) as r:
                audio=r.read(16000001)
                mime=r.headers.get_content_type()
            if len(audio)>16000000 or not audio or not mime.startswith('audio/'): raise ValueError()
        except Exception:
            self.send_error(503,'Local speech unavailable');return
        self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(audio)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(audio)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/api/telemetry':
            try:
                with urlopen(CONFIG['fleet'],timeout=5) as r: result=sanitize(json.load(r))
                status=200
            except Exception:
                result={'ok':False,'error':'Fleet Monitor unreachable','machines':[],'models':[]};status=503
            data=json.dumps(result).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
        if path not in ('/','/index.html','/styles.css','/app.js','/computer.js','/computer.css','/config.json','/favicon.ico'):
            self.send_error(404);return
        super().do_GET()
if __name__=='__main__':
    port=int(sys.argv[1]) if len(sys.argv)>1 else 8002
    ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()
