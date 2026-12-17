"""Measure one local upload in an isolated, temporary library. Prints only metrics."""
from pathlib import Path
import time,os,sys,tempfile,json,ctypes

def peak():
    if sys.platform!='win32':return None
    counters=(ctypes.c_size_t*12)()
    if not ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1),ctypes.byref(counters),ctypes.sizeof(counters)):return None
    return round(counters[1 if ctypes.sizeof(ctypes.c_size_t)==8 else 2]/1048576,1)

def limit_cpu():
    # Constrain only this benchmark and its children, never change system settings.
    p=ctypes.c_void_p(-1)
    a,b=ctypes.c_size_t(),ctypes.c_size_t()
    assert ctypes.windll.kernel32.GetProcessAffinityMask(p,ctypes.byref(a),ctypes.byref(b))
    slots=[1<<i for i in range(64) if (1<<i)&a.value][:2]
    assert ctypes.windll.kernel32.SetProcessAffinityMask(p,ctypes.c_size_t(sum(slots)))
    return len(slots)

def main(path):
    cpus=limit_cpu()
    with tempfile.TemporaryDirectory() as root:
        os.environ['FRAMENOTE_DATA']=root
        import app,engine,gc
        if hasattr(app,'db'):app.db.close()
        app.app.config['HOST']='localhost'
        opts=dict(engine.DEFAULT,local=True,lang='auto',mode='lesson',asr=True,captionMode='auto',fillGaps=True,gapMin=6)
        with app.app.test_client() as client, path.open('rb') as f:
            k=client.post('/start?key='+app.TOKEN,headers={'X-FrameNote':'1'},data={'file':(f,'sample.mp4'),'options':json.dumps(opts)}).get_json()['id']
            while 0<=app.jobs[k]['percent']<100:time.sleep(.12)
            if app.jobs[k]['percent']<0:raise RuntimeError(app.jobs[k]['msg'])
            begin=time.monotonic()
            d=app.present(app.load(k))
            load=time.monotonic()-begin
            cues=d['cues']
            assert cues and all(0<=c['start']<c['end']<=d['duration']+.002 for c in cues)
            assert all(a['end']<=b['start'] for a,b in zip(cues,cues[1:]))
            report=dict(duration=d['duration'],source=d['source'],prepare=d.get('preparation','转码'),
                        seconds=d['elapsed'],load=round(load,3),peakMiB=peak(),raw=len(d['rawCues']),visible=len(cues),
                        scenes=len(d['rows']),chapters=len(d['chapters']),paragraphs=sum(len(c['paragraphs']) for c in d['chapters']),
                        phases={k:round(v,3) for k,v in d['timings'].items()},warning=bool(d['warning']),
                        coverage=d['stats']['coverage'],fusion=d['stats'].get('fusion'))
            begin=time.monotonic()
            question='主键和外键的区别' if d['duration']<700 else '函数如何返回结果'
            response=app.local_agent.respond(app.ROOT/'library.db',app.load,dict(mode='ask',q=question))
            assert 'BGE' in response['engine']
            report.update(cpus=cpus,queryTime=round(time.monotonic()-begin,3),peakAfterMiB=peak(),
                          results=len(response['rows']),studyPoints=d['guide']['total'])
            print(json.dumps(report,ensure_ascii=False))
        gc.collect()

if __name__=='__main__':main(Path(sys.argv[1]))
