"""FrameNote • local video analysis. Time in seconds, frame scores in [0,1]."""
import re, subprocess as sp, math, time, os
from pathlib import Path
import numpy as np
from PIL import Image
import imageio_ffmpeg

HERE=Path(__file__).resolve().parent
FF=imageio_ffmpeg.get_ffmpeg_exe()
HIDE=getattr(sp,'CREATE_NO_WINDOW',0)
def run(*args):
    p=sp.run([FF,'-nostdin','-hide_banner','-loglevel','error','-y',*map(str,args)],
             capture_output=True,creationflags=HIDE)
    if p.returncode:
        raise ValueError(p.stderr.decode(errors='replace')[-650:] or '媒体处理失败')
    return p.stdout

def probe(path):
    raw=sp.run([FF,'-hide_banner','-i',str(path)],capture_output=True,creationflags=HIDE).stderr.decode(errors='replace')
    m=re.search(r'Duration: (\d+):(\d+):([\d.]+)',raw)
    if not m or 'Video:' not in raw:
        raise ValueError('未检测到可读取时长的视频轨道，请更换文件。')
    h,m,s=map(float,m.groups())
    return h*3600+m*60+s,'Audio:' in raw

def transcode(src,out):
    run('-protocol_whitelist','file,pipe','-format_whitelist','mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi','-i',src,'-map','0:v:0','-map','0:a:0?',
        '-vf',"scale='min(1920,iw)':-2:force_original_aspect_ratio=decrease:force_divisible_by=2",
        '-c:v','libx264','-preset','veryfast','-crf','19','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',out)

def stream(path, block, *filters):
    with sp.Popen([FF,'-nostdin','-v','error','-i',str(path),*filters,'pipe:1'],
                  stdout=sp.PIPE,stderr=sp.DEVNULL,creationflags=HIDE) as p:
        try:
            while data:=p.stdout.read(block):
                yield data
            if p.wait():
                raise ValueError('解码失败，请检查媒体格式和文件完整性。')
        finally:
            if p.poll() is None:
                p.kill()

def audio(path):
    # 1600 samples per 0.1 s at 16 kHz
    values=[]
    for b in stream(path,3200,'-vn','-ac','1','-ar','16000','-f','s16le'):
        x=np.frombuffer(b,'<i2').astype(float)/32768
        values.append(float(np.sqrt(np.mean(x*x))))
    return values

def intervals(mask,minimum):
    edges=np.diff(np.r_[0,np.asarray(mask,dtype=int),0])
    return [[int(a)/10,int(b)/10] for a,b in zip(np.where(edges==1)[0],np.where(edges==-1)[0]) if b-a>=minimum]

def features(im):
    rgb=np.asarray(im.resize((128,72)),dtype=np.float32)/255
    y=rgb@np.array([.299,.587,.114],np.float32)
    hist=np.stack([np.histogram(ch,16,(0,1))[0] for ch in rgb.transpose(2,0,1)])/rgb.size
    lap=4*y[1:-1,1:-1]-y[:-2,1:-1]-y[2:,1:-1]-y[1:-1,:-2]-y[1:-1,2:]
    q=float(np.log1p(500*lap.var())*.15-abs(y.mean()-.48)*.2)
    return rgb,hist,q

def distance(a,b,method):
    pixel=float(np.abs(a[0]-b[0]).mean())
    hist=float(np.abs(a[1]-b[1]).sum()/2)
    return {'pixel':pixel,'hist':hist,'mix':.7*pixel+.3*hist}[method]

async def read_text(folder,rows):
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    from winrt.windows.storage import StorageFile
    from winrt.windows.graphics.imaging import BitmapDecoder
    import winrt.windows.storage.streams, winrt.windows.foundation.collections
    engine=OcrEngine.try_create_from_language(Language("zh-Hans-CN")) or OcrEngine.try_create_from_user_profile_languages()
    if not engine: raise RuntimeError('缺少 Windows OCR 语言包')
    for row in rows:
        file=await StorageFile.get_file_from_path_async(str((folder/row['file']).resolve()))
        with await file.open_read_async() as stream:
            decoder=await BitmapDecoder.create_async(stream)
            with await decoder.get_software_bitmap_async() as bitmap:
                row['text']=(await engine.recognize_async(bitmap)).text

def recognize(folder,rows):
    import asyncio
    try:
        asyncio.run(read_text(folder,rows))
        return ''
    except Exception as exc:
        return 'OCR: '+str(exc)

def analyse(folder,opt,progress=lambda *a:None):
    start=time.perf_counter()
    path=folder/'video.mp4'
    dur,sound=probe(path)
    hz=int(opt['hz'])
    threshold=float(opt['threshold'])
    if hz not in (1,2,4,8) or not .005<=threshold<=1:
        raise ValueError('分析参数越界')
    step=1/hz
    rows,trace,signatures=[],[],[]
    prev=best=None
    boundary=0.
    def close(end):
        score,im,t=best
        name=f'{len(rows):05}.jpg'
        sig=np.asarray(im.resize((32,18)),dtype=np.int16)
        match=None
        if opt['dedup']:
            for j,other in enumerate(signatures):
                if np.abs(sig-other).mean()<3.0:
                    match=j
                    break
        signatures.append(sig)
        im.save(folder/name,quality=92)
        rows.append(dict(file=name,t=t,start=boundary,end=end,dup=match,text='',note='',keep=match is None))
    vf=f'tpad=stop_mode=clone:stop_duration=1,fps={hz}:start_time=0,scale=768:432:force_original_aspect_ratio=decrease,pad=768:432:(ow-iw)/2:(oh-ih)/2'
    for i,buf in enumerate(stream(path,768*432*3,'-an','-vf',vf,'-pix_fmt','rgb24','-f','rawvideo')):
        t=i*step
        if t>=dur: break
        im=Image.frombytes('RGB',(768,432),buf)
        f=features(im)
        delta=distance(prev,f,opt['method']) if prev is not None else 0.
        trace.append(round(delta,5))
        if delta>=threshold and t-boundary>=.5:
            close(t)
            if len(rows)>=2000: raise ValueError('场景超过 2000，请调高阈值或先裁短视频。')
            boundary=t
            best=None
        score=f[2]-.06*delta
        # Keep an early stable frame when later quality changes are negligible.
        if best is None or score>best[0]+.005: best=(score,im,t)
        prev=f
        if i%hz==0: progress(5+int(70*t/dur),'分析画面')
    if not best: raise ValueError('没有可用视频帧')
    close(dur)
    progress(77,'测量音频')
    rms=audio(path) if sound else []
    wave=np.array(rms)
    silent=intervals(wave<.006,8)
    # Score two-second windows with local motion and sound level.
    peak=max(max(rms,default=0),1e-6)
    active=[]
    for t in range(0,math.ceil(dur),2):
        v=trace[t*hz:(t+2)*hz]
        motion=min(1,sum(v)/max(len(v),1)/.12)
        soundscore=max(rms[t*10:(t+2)*10],default=0)/peak
        active.append([t,min(t+2,dur),round(100*(.6*motion+.4*soundscore if rms else motion))])
    progress(88,'识别画面文字' if opt['ocr'] else '生成索引')
    warning=recognize(folder,rows) if opt['ocr'] else ''
    return dict(rows=rows,duration=dur,trace=trace,wave=[round(x/peak,4) for x in rms],
                silent=silent,active=sorted(active,key=lambda x:-x[2])[:10],options=opt,
                warning=warning,elapsed=round(time.perf_counter()-start,3))

DEFAULT=dict(method='mix',hz=2,threshold=.14,dedup=True,ocr=True)


