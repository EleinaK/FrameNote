"""FrameNote • local video analysis. Time in seconds, frame scores in [0,1]."""
import threading
import re, subprocess as sp, math, time, os
from pathlib import Path
import numpy as np
from PIL import Image
import imageio_ffmpeg

HERE=Path(__file__).resolve().parent
FF=imageio_ffmpeg.get_ffmpeg_exe()
HIDE=getattr(sp,'CREATE_NO_WINDOW',0)
budget=threading.local()
def workers():
    return 2 if getattr(budget,'lean',True) else 4
def run(*args):
    p=sp.run([FF,'-nostdin','-hide_banner','-loglevel','error','-y','-threads',str(workers()),'-filter_threads','1',*map(str,args)],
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

def transcode(src,out,progress=lambda *args:None):
    # Fast path only for conventional browser-compatible MP4 streams.
    args=('-protocol_whitelist','file,pipe','-format_whitelist','mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi','-i',src,'-map','0:v:0','-map','0:a:0?',
        '-vf',"scale='min(1920,iw)':-2:force_original_aspect_ratio=decrease:force_divisible_by=2",
        '-c:v','libx264','-threads',str(workers()),'-preset','veryfast','-crf','19','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',out)
    raw=sp.run([FF,'-nostdin','-hide_banner',*map(str,args[:6])],capture_output=True,creationflags=HIDE).stderr.decode(errors='replace')
    video=re.search(r'Video: h264 \((?:High|Main|Constrained Baseline|Baseline)\)[^\n]*?yuv420p\b[^\n]*?, (\d+)x(\d+)\b',raw)
    sounds=re.findall(r'Audio: ([^\n]+)',raw)
    if video and re.search(r'Input #0, [^\n]*\bmp4\b',raw) and max(map(int,video.groups()))<=1920 and (not sounds or sounds[0].startswith('aac (LC)')):
        progress(8,'兼容音视频 · 保留原画质')
        try:
            run(*args[:10],'-map_metadata','-1','-map_chapters','-1','-c','copy','-movflags','+faststart',out)
            duration,audio_track=probe(out)
            before,original_audio=probe(src)
            if duration>0 and abs(before-duration)<.25 and original_audio==audio_track:
                return '直接封装'
        except ValueError:pass
    with sp.Popen([FF,'-nostdin','-y','-v','error','-progress','pipe:1','-threads',str(workers()),'-filter_threads','1',*map(str,args)],stdout=sp.PIPE,stderr=sp.STDOUT,creationflags=HIDE) as p:
        try:
            for line in p.stdout:
                if line.startswith(b'out_time='):
                    progress(8,'生成播放副本 · 已处理 '+line[9:17].decode(errors='replace'))
            if p.wait(): raise ValueError('转码失败，请检查视频格式和磁盘空间')
        finally:
            if p.poll() is None:p.kill()

    return '重新编码'

def stream(path, block, *filters):
    with sp.Popen([FF,'-nostdin','-v','error','-threads',str(workers()),'-filter_threads','1','-i',str(path),*filters,'pipe:1'],
                  stdout=sp.PIPE,stderr=sp.DEVNULL,creationflags=HIDE) as p:
        try:
            while data:=p.stdout.read(block):
                yield data
            if p.wait():
                raise ValueError('解码失败，请检查媒体格式和文件完整性。')
        finally:
            if p.poll() is None:
                p.kill()

def audio(path,progress=lambda *args:None):
    # 1600 samples per 0.1 s at 16 kHz
    values=[]
    for b in stream(path,3200,'-vn','-ac','1','-ar','16000','-f','s16le'):
        if len(values)%300==0:progress(79,'音频分析 · '+str(len(values)//10)+' 秒')
        x=np.frombuffer(b,'<i2').astype(float)/32768
        values.append(float(np.sqrt(np.mean(x*x))))
    return values

def intervals(mask,minimum):
    edges=np.diff(np.r_[0,np.asarray(mask,dtype=int),0])
    return [[int(a)/10,int(b)/10] for a,b in zip(np.where(edges==1)[0],np.where(edges==-1)[0]) if b-a>=minimum]

def features(im):
    rgb=np.asarray(im.resize((128,72)),dtype=np.float32)/255
    y=rgb@np.array([.299,.587,.114],np.float32)
    hist=np.stack([np.bincount(ch.ravel(),minlength=16) for ch in np.minimum((rgb*16).astype(np.uint8),15).transpose(2,0,1)])/rgb.size
    lap=4*y[1:-1,1:-1]-y[:-2,1:-1]-y[2:,1:-1]-y[1:-1,:-2]-y[1:-1,2:]
    q=float(np.log1p(500*lap.var())*.15-abs(y.mean()-.48)*.2)
    return rgb,hist,q

def distance(a,b,method):
    pixel=float(np.abs(a[0]-b[0]).mean())
    hist=float(np.abs(a[1]-b[1]).sum()/2)
    return {'pixel':pixel,'hist':hist,'mix':.7*pixel+.3*hist}[method]

async def read_text(folder,rows,progress):
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    from winrt.windows.storage import StorageFile
    from winrt.windows.graphics.imaging import BitmapDecoder
    import winrt.windows.storage.streams, winrt.windows.foundation.collections
    engine=OcrEngine.try_create_from_language(Language("zh-Hans-CN")) or OcrEngine.try_create_from_user_profile_languages()
    if not engine: raise RuntimeError('缺少 Windows OCR 语言包')
    for i,row in enumerate(rows):
        progress(85+int(i*14/len(rows)),f'识别画面文字 {i+1}/{len(rows)}')
        file=await StorageFile.get_file_from_path_async(str((folder/row['file']).resolve()))
        with await file.open_read_async() as stream:
            decoder=await BitmapDecoder.create_async(stream)
            with await decoder.get_software_bitmap_async() as bitmap:
                row['text']=(await engine.recognize_async(bitmap)).text

def recognize(folder,rows,progress):
    import asyncio
    try:
        asyncio.run(read_text(folder,rows,progress))
        return ''
    except InterruptedError:raise
    except Exception as exc:
        return 'OCR: '+str(exc)

def analysis_area(path,opt):
    # The preview uses original-video coordinates. Analysis uses a letterboxed 768x432 frame.
    mode=opt.get('areaMode','auto')
    if mode not in ('focus','ignore'):return None
    box=list(map(float,opt.get('areaBox','').split(',')))
    if len(box)!=4 or not (0<=box[0]<box[2]<=1 and 0<=box[1]<box[3]<=1):raise ValueError('画面选区无效')
    raw=sp.run([FF,'-hide_banner','-i',str(path)],capture_output=True,creationflags=HIDE).stderr.decode(errors='replace')
    m=re.search(r'Video: [^\n]*?(\d{2,5})x(\d{2,5})(?:[ ,\[])',raw)
    w,h=map(int,m.groups()) if m else (768,432)
    scale=min(768/w,432/h)
    dx,dy=(768-w*scale)/2,(432-h*scale)/2
    return tuple(round(x*scale*(h if i%2 else w)+(dy if i%2 else dx)) for i,x in enumerate(box))

def block_change(a,b,c,ignore_bottom):
    # 12 x 9 blocks; require a persistent change spread over several text-sized patches.
    if a is None or c is None:return 0.
    diff=np.abs(a-b)>38
    if ignore_bottom:diff[168:]=False
    n=int(diff.sum())
    if n<145 or n>22000:return 0.
    still=diff & (np.abs(b-c)<23) & (np.abs(a-c)>32)
    if still.sum()<n*.68:return 0.
    blocks=still.reshape(9,24,12,32).mean(axis=(1,3))
    if (blocks>.028).sum()<2:return 0.
    return round(float(blocks.max()),5)

def samples(path,vf,hz,enabled,box,mode):
    from collections import deque
    q=deque()
    ahead=max(1,round(hz*.5)) if enabled else 0
    for buf in stream(path,768*432*3,'-an','-vf',vf,'-pix_fmt','rgb24','-f','rawvideo'):
        original=Image.frombytes('RGB',(768,432),buf)
        view=original
        if box:
            if mode=='focus':view=original.crop(box).resize(original.size)
            else:
                view=original.copy()
                view.paste((0,0,0),box)
        small=np.asarray(view.convert('L').resize((384,216)),dtype=np.int16) if enabled else None
        q.append((original,features(view),small))
        if len(q)>ahead:yield *q.popleft(),q[-1][2] if q else None
    while q:yield *q.popleft(),q[-1][2] if q else None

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
    pixels,histograms=[],[]
    prev=best=None
    boundary=0.
    pair=None
    enabled=opt.get('local',True)
    box=analysis_area(path,opt)
    local=[]
    old=None
    reason='首帧'
    local_gap=2.0
    def close(end):
        score,im,t=best
        name=f'{len(rows):05}.jpg'
        sig=np.asarray(im.resize((32,18)),dtype=np.int16)
        match=None
        if opt['dedup']:
            for j,other in enumerate(signatures):
                if np.abs(sig-other).mean()<3.0:
                    if reason=="局部变化" and j==len(signatures)-1:continue
                    match=j
                    break
        signatures.append(sig)
        im.save(folder/name,quality=92)
        rows.append(dict(file=name,comparison=pair,reason=reason,quality=round(score,5),t=t,start=boundary,end=end,dup=match,text='',note='',keep=match is None))
    vf=f'tpad=stop_mode=clone:stop_duration=1,fps={hz}:start_time=0,scale=768:432:force_original_aspect_ratio=decrease,pad=768:432:(ow-iw)/2:(oh-ih)/2'
    for i,(im,f,small,future) in enumerate(samples(path,vf,hz,enabled,box,opt.get('areaMode'))):
        t=i*step
        if t>=dur:break
        strength=block_change(old,small,future,box is None) if enabled else 0.
        old=small
        local.append(strength)
        p=float(np.abs(prev[0]-f[0]).mean()) if prev else 0.
        h=float(np.abs(prev[1]-f[1]).sum()/2) if prev else 0.
        pixels.append(p)
        histograms.append(h)
        delta={'pixel':p,'hist':h,'mix':.7*p+.3*h}[opt['method']]
        trace.append(delta)
        whole=delta>=threshold and t-boundary>=.5
        fine=strength>=.075 and t-boundary>=local_gap and dur-t>=.5
        if whole or fine:
            close(t)
            if len(rows)>=2000: raise ValueError('场景超过 2000，请调高阈值或先裁短视频。')
            boundary=t
            reason="整帧变化" if whole else "局部变化"
            # Show precisely the 128×72 inputs used by features(), not the player seek result.
            diff=np.abs(f[0]-prev[0]).mean(axis=2)
            ramp=np.clip(diff*3,0,1)
            heat=np.stack([ramp*255,np.sqrt(ramp)*185,22+55*ramp],axis=-1)
            canvas=np.concatenate([prev[0]*255,f[0]*255,heat],axis=1)
            pair=f'ca{len(rows):05}.jpg'
            Image.fromarray(np.uint8(np.clip(canvas,0,255))).save(folder/pair,quality=93,subsampling=0)
            best=None
        score=f[2]-.06*delta
        # Keep an early stable frame when later quality changes are negligible.
        if best is None or score>best[0]+.005: best=(score,im,t)
        prev=f
        if i%hz==0: progress(5+int(70*t/dur),f'已采样 {i+1} 帧 · 检出 {len(rows)} 次切换')
    if not best: raise ValueError('没有可用视频帧')
    close(dur)
    frame_done=time.perf_counter()
    progress(77,'测量音频')
    rms=audio(path,progress) if sound else []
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
    audio_done=time.perf_counter()
    progress(84,'识别画面文字' if opt['ocr'] else '生成索引')
    warning=recognize(folder,rows,progress) if opt['ocr'] else ''
    timings=dict(visual=frame_done-start,audio=audio_done-frame_done,ocr=time.perf_counter()-audio_done)
    return dict(rows=rows,duration=dur,localTrace=local,trace=trace,pixels=pixels,histograms=histograms,timings=timings,wave=[round(x/peak,4) for x in rms],
                silent=silent,active=sorted(active,key=lambda x:-x[2])[:10],options=opt,
                warning=warning,elapsed=round(time.perf_counter()-start,3))

DEFAULT=dict(method='mix',hz=2,threshold=.14,dedup=True,ocr=True)




