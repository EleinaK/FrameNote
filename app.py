"""Local-only FrameNote launcher and HTTP API."""
import os,sys,uuid,secrets,json,sqlite3,threading,shutil,webbrowser,tempfile,logging
from pathlib import Path
from flask import Flask,request,send_file,abort,jsonify
from werkzeug.serving import make_server
from werkzeug.exceptions import HTTPException
from engine import HERE,analyse,transcode,run,probe
from exports import export,clip

ROOT=Path(os.environ.get('FRAMENOTE_DATA',Path(os.environ['LOCALAPPDATA'])/'FrameNote')).resolve()
ROOT.mkdir(parents=True,exist_ok=True)
TOKEN=secrets.token_urlsafe(24)
app=Flask(__name__,static_folder=None)
app.config['MAX_CONTENT_LENGTH']=8*1024**3
jobs={}
with sqlite3.connect(ROOT/'library.db') as db:
    db.execute('CREATE TABLE IF NOT EXISTS library(id TEXT PRIMARY KEY, data TEXT)')

def save(k,d):
    with sqlite3.connect(ROOT/'library.db') as c:
        c.execute('INSERT OR REPLACE INTO library VALUES (?,?)',(k,json.dumps(d,ensure_ascii=False)))
def load(k):
    with sqlite3.connect(ROOT/'library.db') as c:
        row=c.execute('SELECT data FROM library WHERE id=?',(k,)).fetchone()
    if not row: abort(404)
    return json.loads(row[0])

@app.before_request
def guard():
    if request.host!=app.config['HOST'] or request.args.get('key')!=TOKEN: abort(403)
    if request.method!='GET' and request.headers.get('X-FrameNote')!='1': abort(403)
@app.after_request
def headers(resp):
    resp.headers['Referrer-Policy']='no-referrer'
    resp.headers['X-Frame-Options']='DENY'
    resp.headers['X-Content-Type-Options']='nosniff'
    return resp
@app.errorhandler(Exception)
def failed(err):
    return jsonify(error=str(err)),err.code if isinstance(err,HTTPException) else 400
@app.get('/')
def index(): return send_file(HERE/'index.html')
@app.get('/library')
def library():
    with sqlite3.connect(ROOT/'library.db') as c:
        return [dict(id=k,name=json.loads(s)['name']) for k,s in c.execute('SELECT id,data FROM library ORDER BY rowid DESC')]

@app.post('/start')
def start():
    opts=json.loads(request.form['options'])
    k=uuid.uuid4().hex
    folder=ROOT/k
    folder.mkdir()
    item=request.files.get('file')
    try:
        if item:
            name=Path(item.filename).name
            if Path(name).suffix.lower() not in ('.mp4','.mkv','.mov','.avi','.webm','.m4v'):
                raise ValueError('不支持该扩展名')
            item.save(folder/'source.bin')
        elif request.form.get('id'):
            old=request.form['id']
            name=load(old)['name']
            shutil.copyfile(ROOT/old/'video.mp4',folder/'video.mp4')
        else:
            name='声音实验室 · 演示课程'
            shutil.copyfile(HERE/'demo.mp4',folder/'video.mp4')
    except Exception:
        shutil.rmtree(folder,ignore_errors=True)
        raise
    def progress(p,msg): jobs[k]=dict(percent=p,msg=msg)
    def worker():
        try:
            if item:
                transcode(folder/'source.bin',folder/'video.mp4')
                (folder/'source.bin').unlink()
            d=analyse(folder,opts,progress)
            d.update(name=name,id=k)
            save(k,d)
            progress(100,'完成')
        except Exception as e:
            jobs[k]=dict(percent=-1,msg=str(e))
            shutil.rmtree(folder,ignore_errors=True)
    progress(2,'准备播放副本，长视频转码可能需要几分钟')
    threading.Thread(target=worker,daemon=True).start()
    return {'id':k}
@app.get('/status/<k>')
def status(k): return jobs[k]
@app.get('/data/<k>')
def data(k): return load(k)
@app.get('/media/<k>/<name>')
def media(k,name):
    import re
    if not re.fullmatch('[0-9a-f]{32}',k) or not re.fullmatch(r'video\.mp4|[0-9a-f]+\.jpg',name): abort(404)
    return send_file(ROOT/k/name,conditional=True)
@app.post('/edit/<k>')
def edit(k):
    d=load(k)
    for r,fields in zip(d['rows'],request.json,strict=True):
        r.update(keep=bool(fields['keep']),note=str(fields['note'])[:3000])
    save(k,d)
    return {'ok':True}
@app.post('/add/<k>')
def add(k):
    d=load(k)
    t=float(request.json['time'])
    if not 0<=t<d['duration']: raise ValueError('请定位到视频结束前')
    name=uuid.uuid4().hex+'.jpg'
    run('-ss',t,'-i',ROOT/k/'video.mp4','-frames:v','1','-vf','scale=768:432:force_original_aspect_ratio=decrease,pad=768:432:(ow-iw)/2:(oh-ih)/2',ROOT/k/name)
    if not (ROOT/k/name).exists(): raise ValueError('请向前移动一点后重试')
    d['rows'].append(dict(file=name,t=t,start=t,end=min(t+3,d['duration']),dup=None,text='',note='',keep=True,manual=True))
    save(k,d)
    return d
@app.post('/delete/<k>')
def delete(k):
    load(k)
    shutil.rmtree(ROOT/k)
    with sqlite3.connect(ROOT/'library.db') as c: c.execute('DELETE FROM library WHERE id=?',(k,))
    return {'ok':True}
@app.post('/export/<k>/<kind>')
def download(k,kind):
    d=load(k)
    if kind not in ('mp4','jpg','pdf','zip','md','json'): abort(404)
    tmp=tempfile.mkdtemp(dir=ROOT)
    out=Path(tmp)/('FrameNote.'+('zip' if kind=='md' else kind))
    try:
        if kind=='mp4': clip(ROOT/k,request.json['spans'],out,d['duration'])
        else: export(ROOT/k,d,kind,out)
        response=send_file(out,as_attachment=True,conditional=False)
        response.direct_passthrough=False
        response.call_on_close(lambda:shutil.rmtree(tmp,ignore_errors=True))
        return response
    except Exception:
        shutil.rmtree(tmp,ignore_errors=True)
        raise

@app.post('/quit')
def quit_app():
    threading.Thread(target=server.shutdown,daemon=True).start()
    return {'ok':True}

if __name__=='__main__':
    logging.getLogger('werkzeug').disabled=True
    server=make_server('127.0.0.1',0,app,threaded=True)
    app.config['HOST']='127.0.0.1:'+str(server.server_port)
    url='http://'+app.config['HOST']+'/?key='+TOKEN
    if '--test' in sys.argv:
        (ROOT/'test-url').write_text(url)
    else:
        print('FrameNote | Close this console to exit.\n'+url,flush=True)
        webbrowser.open(url)
    server.serve_forever()

