"""Loopback-only video QA, with incremental NDJSON progress and private uploads."""
import json
import os
from pathlib import Path
import secrets
import re
import subprocess
import tempfile
import threading
import time
import webbrowser
from http.server import SimpleHTTPRequestHandler

from semantic_memory import Memory,Video
from server import LocalServer, MODEL, ROOT, urlopen
from verification import pipeline

PAGE = ROOT/'semantic'
URL = 'http://127.0.0.1:18645'
SCENES = json.loads((ROOT/'scenes.json').read_text())
PATHS = {s['id']:PAGE/'clips'/(s['id']+'.mp4') for s in SCENES}
PATHS['plaza'] = ROOT/'studio/plaza.mp4'
videos={}
registry=threading.Lock()
inference=threading.Lock()
UPLOADS = tempfile.TemporaryDirectory(prefix='semantic-demo-')


def ready():
    try:
        with urlopen(MODEL+'/v1/models', timeout=2) as r:
            return 'Qwen3VL-2B' in r.read().decode()
    except OSError:
        return False


def video_for(name):
    with registry:
        if name not in videos:
            if name not in PATHS:
                raise ValueError('该视频已失效，请重新导入')
            videos[name]=Video(PATHS[name])
        return videos[name]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(PAGE),**kwargs)

    def log_message(self,*args):
        pass

    def reply(self, body, status=200):
        payload=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path=='/health':
            return self.reply(dict(semantic=True,version=2,ready=ready()))
        if self.path=='/scenes':
            return self.reply(SCENES)
        for name, path in PATHS.items():
            if self.path.split('?')[0] != f'/clips/{name}.mp4':
                continue
            size=path.stat().st_size
            start,end=0,size-1
            interval=re.fullmatch(r'bytes=([0-9]*)-([0-9]*)', self.headers.get('Range',''))
            if interval:
                first,last=interval.groups()
                if first:
                    start=int(first)
                    if last:
                        end=min(end,int(last))
                else:
                    start=max(0,size-int(last or 0))
                if start>end:
                    self.send_response(416)
                    self.send_header('Content-Range',f'bytes */{size}')
                    self.end_headers()
                    return
            self.send_response(206 if interval else 200)
            self.send_header('Accept-Ranges','bytes')
            if interval:
                self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
            self.send_header('Content-Type','video/mp4')
            self.send_header('Content-Length',str(end-start+1))
            self.end_headers()
            try:
                with path.open('rb') as f:
                    f.seek(start)
                    while f.tell()<=end:
                        block=f.read(min(65536,end+1-f.tell()))
                        if not block:
                            break
                        self.wfile.write(block)
            except (BrokenPipeError,ConnectionResetError):
                pass
            return
        super().do_GET()

    def upload(self,size):
        if size<1 or size>1024**3:
            return self.reply({'error':'请选择 1 GB 以内的视频。'},413)
        name=secrets.token_hex(16)
        path=Path(UPLOADS.name)/(name+'.mp4')
        try:
            with path.open('wb') as f:
                while size:
                    block=self.rfile.read(min(size,1024**2))
                    if not block:
                        raise ValueError('上传中断')
                    f.write(block)
                    size-=len(block)
            video=Video(path)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        with registry:
            videos[name]=video
        self.reply({'id':name})

    def emit(self,event):
        self.wfile.write((json.dumps(event,ensure_ascii=False)+'\n').encode())
        self.wfile.flush()

    def do_POST(self):
        streaming=False
        try:
            if self.headers.get('Origin') not in (None, URL, 'http://localhost:18645'):
                return self.send_error(403)
            length=int(self.headers.get('Content-Length',0))
            if self.path=='/upload':
                return self.upload(length)
            if self.path not in ('/sample','/ask') or not 0<length<=8192:
                return self.send_error(400)
            data=json.loads(self.rfile.read(length))
            video=video_for(data['id'])
            t=float(data['time'])
            policy='uniform' if data.get('policy')=='uniform' else 'active'
            if self.path=='/sample':
                mem=Memory(video,t,policy)
                return self.reply(mem.report())
            question=data['question'].strip()[:400]
            if not question:
                raise ValueError('请输入问题')
            if not ready():
                raise ValueError('本地模型尚未就绪，请稍后重试。')
            self.send_response(200)
            self.send_header('Content-Type','application/x-ndjson; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            streaming=True
            self.emit(dict(stage='start',question=question,time=t))
            mem=Memory(video,t,policy)
            with inference:
                for event in pipeline(mem,question,bool(data.get('thorough'))):
                    self.emit(event)
        except (BrokenPipeError,ConnectionResetError):
            return
        except Exception as exc:
            if streaming:
                self.emit(dict(stage='error',error=str(exc)))
            else:
                self.reply(dict(error=str(exc)),400)


def main():
    os.chdir(ROOT)
    server=LocalServer(('127.0.0.1',18645),Handler)
    process=None
    if not ready():
        process=subprocess.Popen(['llama-server','--offline','--host','127.0.0.1','--port','18644',
            '-m','.runtime/Qwen3VL-2B-Instruct-Q4_K_M.gguf','--mmproj',
            '.runtime/mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf','-c','8192','-np','1','--no-ui'])
    print('循迹 · 语义视频问答',URL,'  Ctrl+C 关闭',flush=True)
    if not os.getenv('NO_BROWSER'):
        threading.Thread(target=webbrowser.open,args=(URL,),daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if process:
            process.terminate()
            process.wait()
        UPLOADS.cleanup()


if __name__=='__main__':
    main()

