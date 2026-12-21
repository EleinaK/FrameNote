"""Local-only FrameNote launcher and HTTP API."""
import os,sys,uuid,secrets,json,sqlite3,threading,shutil,webbrowser,tempfile,logging
from pathlib import Path
from contextlib import closing
from flask import Flask,request,send_file,abort,jsonify
from werkzeug.serving import make_server
from werkzeug.exceptions import HTTPException
from engine import HERE,analyse,transcode,run,probe
from exports import export,clip
import speech,digest,time,subprocess,captions,fusion,study,local_agent,engine
import generation
import providers
connection=providers.Settings()
writers={}
admission=threading.Lock()
cancelled=set()
leave=None

ROOT=Path(os.environ.get('FRAMENOTE_DATA',Path(os.environ['LOCALAPPDATA'])/('FrameNoteCourseR4Base' if not generation.ACTIVE else 'FrameNoteCourseR4Light' if generation.STRENGTH==.55 else 'FrameNoteCourseR4'))).resolve()
ROOT.mkdir(parents=True,exist_ok=True)
TOKEN=secrets.token_urlsafe(24)
app=Flask(__name__,static_folder=None)
app.config['MAX_CONTENT_LENGTH']=8*1024**3
jobs={}
with closing(sqlite3.connect(ROOT/'library.db')) as db, db:
    db.execute('CREATE TABLE IF NOT EXISTS library(id TEXT PRIMARY KEY, data TEXT)')

    local_agent.setup(db)
    generation.setup(db)

@app.post('/search')
def search():
    return local_agent.respond(ROOT/'library.db',load,request.json)

def save(k,d):
    with closing(sqlite3.connect(ROOT/'library.db')) as c, c:
        c.execute('INSERT INTO library VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',(k,json.dumps(d,ensure_ascii=False)))
def load(k):
    with closing(sqlite3.connect(ROOT/'library.db')) as c, c:
        row=c.execute('SELECT data FROM library WHERE id=?',(k,)).fetchone()
    if not row: abort(404)
    d=json.loads(row[0])
    d.pop('ai',None)
    identify(d)
    if d.get('revision')!=42:digest.build(d,d['chapters'] if d.get('custom') else None)
    return d

def identify(d):
    for c in d['cues']:
        c.setdefault('uid',digest.fingerprint(c['start'],c['text']))
        c.setdefault('origin',d.get('captionOrigin',d['source']))

def statistics(d,cues):
    voice=d.get('voice',[])
    covered=0
    spans=speech.union(cues)
    total=sum(b-a for a,b in voice)
    for a,b in voice:
        covered+=b-a-sum(y-x for x,y in speech.gaps(a,b,spans))
    origins={}
    for c in cues:
        label=c.get('origin',d.get('captionOrigin',d['source']))
        origins[label]=origins.get(label,0)+1
    return dict(voice=round(total,1) if 'voice' in d else None,
                covered=round(covered,1),coverage=round(100*covered/total,1) if total else None,
                origins=origins,local=sum(x.get('reason')=='局部变化' for x in d['rows']))

def present(d):
    identify(d)
    cues=digest.visible(d,False)
    stats=statistics(d,cues)
    stats['fusion']=fusion.attach(d,cues)
    stats['baseline']=d.get('baseCoverage')
    public={k:v for k,v in d.items() if k!='voiceCheck'}
    items=digest.board(d)
    with closing(sqlite3.connect(ROOT/'library.db')) as db:
        pos=db.execute('SELECT position FROM resume42 WHERE video=?',(d['id'],)).fetchone()
    return dict(public,resume=pos[0] if pos else 0,writer=generation.lookup(ROOT/'library.db',d,cues,connection.kind),project=fusion.TITLE,version=fusion.VERSION,items=items,guide=study.build(d,cues,items),
                rawCues=d['cues'],cues=cues,stats=stats)

@app.route('/terms',methods=['GET','POST'])
def terms():
    path=ROOT/'terms.json'
    if request.method=='GET':
        return jsonify(json.loads(path.read_text('utf8')) if path.exists() else [])
    rows=request.json
    if not isinstance(rows,list) or len(rows)>500:raise ValueError('最多保存 500 个术语')
    result={}
    for pair in rows:
        if not isinstance(pair,list) or len(pair)!=2 or not all(isinstance(x,str) and 0<len(x.strip())<=100 for x in pair):
            raise ValueError('每行需填写原词和替换词，最长 100 个字符')
        a,b=map(str.strip,pair)
        if a in result:raise ValueError('原词重复：'+a)
        result[a]=b
    tmp=ROOT/(uuid.uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(list(result.items()),ensure_ascii=False),'utf8')
    tmp.replace(path)
    return jsonify(list(result.items()))

@app.before_request
def guard():
    if request.host!=app.config['HOST'] or request.args.get('key')!=TOKEN: abort(403)
    if request.method!='GET' and request.headers.get('X-FrameNote')!='1': abort(403)
@app.after_request
def headers(resp):
    resp.headers['Content-Security-Policy']="default-src 'self'; connect-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'self'"
    resp.headers['Referrer-Policy']='no-referrer'
    resp.headers['X-Frame-Options']='DENY'
    resp.headers['X-Content-Type-Options']='nosniff'
    return resp
@app.errorhandler(Exception)
def failed(err):
    return jsonify(error=str(err)),err.code if isinstance(err,HTTPException) else 400
@app.get('/')
def index():
    global leave
    if leave:leave.cancel()
    return send_file(HERE/'index.html')
@app.post('/leave')
def left():
    global leave
    if '--test' not in sys.argv:
        if leave:leave.cancel()
        def end_after_jobs():
            while any(0<=j['percent']<100 for j in jobs.copy().values()):time.sleep(1)
            server.shutdown()
        leave=threading.Timer(12,end_after_jobs)
        leave.daemon=True
        leave.start()
    return {'ok':True}
@app.get('/library')
def library():
    with closing(sqlite3.connect(ROOT/'library.db')) as c, c:
        return [dict(id=k,name=name,mode=mode,resume=pos or 0) for k,name,mode,pos in c.execute(
            "SELECT id,json_extract(data,'$.name'),json_extract(data,'$.mode'),position FROM library LEFT JOIN resume42 ON id=video ORDER BY library.rowid DESC")]

@app.post('/position/<k>')
def position(k):
    import math
    pos,stamp=float(request.json['position']),float(request.json['stamp'])
    if not (math.isfinite(pos) and math.isfinite(stamp) and pos>=0):abort(400)
    with closing(sqlite3.connect(ROOT/'library.db',timeout=8)) as db,db:
        db.execute('''INSERT INTO resume42 SELECT id,?,? FROM library WHERE id=? AND ?>=0 AND ?<=json_extract(data,'$.duration')+.2
                      ON CONFLICT(video) DO UPDATE SET position=excluded.position,stamp=excluded.stamp
                      WHERE excluded.stamp>=resume42.stamp''',(pos,stamp,k,pos,pos))
    return {'ok':True}

@app.route('/connect',methods=['GET','POST'])
def connect():
    global connection
    with admission:
        if request.method=='POST':
            if writers:raise ValueError('请等待当前总结结束再切换')
            connection=providers.configure(request.get_json(),connection)
        return connection.public()

@app.post('/connect/check')
def check_connection():
    cfg=providers.configure(request.get_json(),connection)
    if cfg.kind=='dsh':
        return dict(message=providers.acp(None,threading.Event()))
    if cfg.kind=='api':
        providers.chat(cfg,'请仅回复 OK。',threading.Event())
        return dict(message='已收到模型回复，接口可用')
    return dict(message='离线模式无需连接服务')

@app.post('/connect/preview/<k>')
def preview_connection(k):
    cfg=connection
    if cfg.kind=='local' or request.json.get('provider')!=cfg.kind:
        raise ValueError('总结方式已变更，请重新选择')
    section=request.json.get('range',request.json.get('section',-1))
    return providers.build(cfg,load(k),section)[2]

@app.get('/writer/<k>')
def writer(k):
    d=load(k)
    return generation.lookup(ROOT/'library.db',d,digest.visible(d,False),connection.kind)

@app.post('/review/<k>')
def review(k):
    payload=request.json
    generation.review(ROOT/'library.db',k,payload['scope'],payload['action'],payload.get('text'),payload['revision'],connection.kind)
    return writer(k)

@app.get('/running42')
def running():
    with admission:
        return next((dict(id=i,video=jobs[i]['video']) for i in writers),{})


@app.post('/start')
def start():
    with admission:
        if writers:raise ValueError('请等待总结结束。')
        return start_video()
def start_video():
    opts=json.loads(request.form['options'])
    mode=opts.get('mode','lesson')
    if mode not in ('lesson','meeting'): abort(400)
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
            if (ROOT/old/'embedded.srt').is_file():
                shutil.copyfile(ROOT/old/'embedded.srt',folder/'embedded.srt')
        else:
            name='声学入门' if mode=='lesson' else '产品发布'
            shutil.copyfile(HERE/(mode+'.mp4'),folder/'video.mp4')
    except Exception:
        shutil.rmtree(folder,ignore_errors=True)
        raise
    begin=time.monotonic()
    def progress(p,msg):
        if k in cancelled:
            cancelled.discard(k)
            raise InterruptedError('任务已取消')
        jobs[k]=dict(percent=p,msg=msg,seconds=round(time.monotonic()-begin,2))
    request_id=request.form.get('id')
    def worker():
        engine.budget.lean=bool(opts.get('lean',True))
        try:
            prep='复用播放副本' if request_id else '内置样片'
            if item:
                captions.embedded(folder/'source.bin',folder,progress,opts.get('lang','auto'))
                prep=transcode(folder/'source.bin',folder/'video.mp4',progress)
                (folder/'source.bin').unlink()
            t=time.monotonic()
            progress(20,'读取媒体轨道')
            d=analyse(folder,opts,lambda p,s:progress(20+int(p*.44),s))
            d['timings']['prepare']=t-begin
            t=time.monotonic()
            d.update(name=name,preparation=prep,id=k,mode=mode,cues=[],source='无字幕')
            d['cues'],d['source']=captions.resolve(folder,d,opts,progress)
            d['captionOrigin']=d['source']
            identify(d)
            d['clean']=d['source'] not in ('内嵌字幕','画面字幕')
            if d['source'] in ('内嵌字幕','画面字幕'):
                d['baseCoverage']=statistics(d,[c for c in d['cues'] if c['origin']!='补听'])['coverage']
                d['filledCoverage']=statistics(d,d['cues'])['coverage']
            d['timings']['asr']=time.monotonic()-t
            t=time.monotonic()
            progress(98,'生成章节和摘要')
            digest.build(d)
            d['timings']['digest']=time.monotonic()-t
            d['initialCues']=len(d['cues'])
            d['elapsed']=round(time.monotonic()-begin,2)
            save(k,d)
            progress(100,'完成')
        except Exception as e:
            jobs[k]=dict(percent=-1,msg=str(e))
            shutil.rmtree(folder,ignore_errors=True)
    progress(2,'准备播放副本')
    threading.Thread(target=worker,daemon=True).start()
    return {'id':k}
@app.post('/summarize/<k>')
def summarize(k):
    d=load(k)
    section=request.json.get('range',request.json.get('section',-1))
    scope=generation.scope_id(d,section)
    cfg=connection
    if request.json.get('provider','local')!=cfg.kind:
        raise ValueError('总结方式已变化，请刷新页面')
    if cfg.kind!='local':
        prepared=providers.build(cfg,d,section)
        if request.json.get('approval')!=prepared[2]['approval']:
            raise ValueError('尚未确认文本或内容有变，请重新预览')
    force=bool(request.json.get('force'))
    stop=threading.Event()
    token=uuid.uuid4().hex
    begin=time.monotonic()
    def progress(p,msg,meta=None):
        jobs[token]=dict(percent=p,msg=msg,seconds=round(time.monotonic()-begin,1),video=k,scope=scope,provider=cfg.kind,**(meta or {}))
    def worker():
        p,msg=100,'总结完成 · '+cfg.label
        try:
            if cfg.kind=='local':
                generation.generate(ROOT/'library.db',d,digest.visible(d,False),section,stop,progress,force,staged=True)
            else:
                providers.generate(cfg,ROOT/'library.db',d,prepared,stop,progress)
        except Exception as err:
            p,msg=-1,str(err)
        finally:
            with admission:
                writers.pop(token,None)
                progress(p,msg)
    with admission:
        if writers or any(0<=j['percent']<100 for j in jobs.copy().values()):
            raise ValueError('请等待当前分析或总结完成。')
        if cfg is not connection:raise ValueError('配置已变更，请重新确认')
        writers[token]=stop
        progress(1,'正在准备总结 · '+cfg.label)
        threading.Thread(target=worker,daemon=True).start()
    return {'id':token}

@app.post('/cancel/<k>')
def cancel(k):
    event=writers.get(k)
    if event:event.set()
    elif k in jobs and 0<=jobs[k]['percent']<98:cancelled.add(k)
    return {'ok':True}

@app.post('/content/<k>')
def content(k):
    d=load(k)
    manual=None
    if 'file' in request.files:
        raw=request.files['file'].read(12_000_001)
        if len(raw)>12_000_000:raise ValueError('字幕文件过大')
        d['cues']=speech.parse(raw,d['duration'])
        d['source']='导入字幕'
        for c in d['cues']:c['origin']='导入字幕'
        identify(d)
    elif 'chapters' in request.json:
        manual=sorted([dict(t=round(float(r['t']),3),title=str(r['title'])[:100]) for r in request.json['chapters']],key=lambda r:r['t'])
        starts=[r['t'] for r in manual]
        if not starts or starts[0]!=0 or len(starts)>3000 or len(set(starts))!=len(starts) or not all(0<=t<d['duration'] for t in starts):
            raise ValueError('章节必须从 0 秒开始，且时间不能重复或越界')
        d['custom']=True
    elif 'annotation' in request.json:
        digest.annotate(d,request.json['annotation'])
        save(k,d)
        return present(d)
    else:
        if not set(request.json).issubset({'cues','mode','reset','clean'}):abort(400)
        if 'clean' in request.json:d['clean']=bool(request.json['clean'])
        if 'cues' in request.json:
            incoming=request.json['cues']
            originals={c['uid']:c.get('originalText',c['text']) for c in d['cues']}
            clocks={(c['start'],c['end'],c['text']):c['clock'] for c in d['cues'] if c.get('clock')}
            d['cues']=speech.validate(request.json['cues'],d['duration'])
            import re
            used=set()
            for c,raw in zip(d['cues'],sorted(incoming,key=lambda x:float(x['start']))):
                uid=raw.get('uid','')
                if isinstance(uid,str) and re.fullmatch('[0-9a-f]{24}',uid) and uid not in used:
                    c['uid']=uid
                else:c['uid']=uuid.uuid4().hex[:24]
                used.add(c['uid'])
                if c['uid'] in originals and originals[c['uid']]!=c['text']:
                    c['originalText']=originals[c['uid']]
                c['origin']=raw.get('origin') if raw.get('origin') in ('本地听写','内嵌字幕','画面字幕','补听','导入字幕','校订字幕') else '校订字幕'
                if raw.get('fixed'):c['fixed']=True
                mark=clocks.get((c['start'],c['end'],c['text']))
                if mark:c['clock']=mark
            d['source']='校订字幕'
        if request.json.get('mode') in ('lesson','meeting'):d['mode']=request.json['mode']
        if request.json.get('reset'):d['custom']=False
    if d.get('custom') and manual is None:manual=d['chapters']
    digest.build(d,manual)
    save(k,d)
    return present(d)

@app.get('/status/<k>')
def status(k): return jobs[k]
@app.get('/data/<k>')
def data(k): return present(load(k))
@app.get('/media/<k>/<name>')
def media(k,name):
    import re
    if not re.fullmatch('[0-9a-f]{32}',k) or not re.fullmatch(r'video\.mp4|[0-9a-f]+\.jpg',name): abort(404)
    return send_file(ROOT/k/name,conditional=True)
@app.post('/edit/<k>')
def edit(k):
    d=load(k)
    for r,fields in zip(d['rows'],request.json,strict=True):
        r.update(keep=bool(fields['keep']),star=bool(fields.get('star')),note=str(fields['note'])[:3000])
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
    return present(d)
@app.post('/delete/<k>')
def delete(k):
    with admission:
        if any(jobs[i].get('video')==k for i in writers):raise ValueError('请先停止此视频的总结任务。')
    load(k)
    shutil.rmtree(ROOT/k)
    with closing(sqlite3.connect(ROOT/'library.db')) as c, c: c.execute('DELETE FROM library WHERE id=?',(k,))
    return {'ok':True}
@app.post('/export/<k>/<kind>')
def download(k,kind):
    d=load(k)
    if kind not in ('html','mp4','jpg','pdf','zip','md','json','srt','vtt','txt','outline'): abort(404)
    tmp=tempfile.mkdtemp(dir=ROOT)
    out=Path(tmp)/('FrameNote.'+dict(md='zip',outline='txt').get(kind,kind))
    try:
        if kind=='html':study.illustration(ROOT/k,present(d),out)
        elif kind=='mp4': clip(ROOT/k,request.json['spans'],out,d['duration'])
        elif kind in ('srt','vtt','txt','outline'):
            out.write_text(digest.outline(d) if kind=='outline' else speech.subs(digest.visible(d),kind),'utf8')
        else: export(ROOT/k,present(d) if kind=='json' else d,kind,out)
        response=send_file(out,as_attachment=True,conditional=False)
        response.direct_passthrough=False
        response.call_on_close(lambda:shutil.rmtree(tmp,ignore_errors=True))
        return response
    except Exception:
        shutil.rmtree(tmp,ignore_errors=True)
        raise

@app.post('/quit')
def quit_app():
    for event in writers.copy().values():event.set()
    for _ in range(40):
        if not writers:break
        time.sleep(.05)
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
        if sys.stdout:print('FrameNote | Close this console to exit.\n'+url,flush=True)
        edge=Path(os.environ.get('ProgramFiles(x86)',''))/'Microsoft/Edge/Application/msedge.exe'
        if edge.is_file():
            subprocess.Popen([str(edge),'--app='+url,'--window-size=1460,970'])
        else:webbrowser.open(url)
    server.serve_forever()
