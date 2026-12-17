"""Local caption discovery. Keep source tracks separate from editable project cues."""
import asyncio,difflib,re,subprocess,math
from collections import Counter
import numpy as np
from engine import FF,HIDE,stream,run
import speech

INPUT=['-protocol_whitelist','file,pipe','-format_whitelist','mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi']
def embedded(path,folder,progress,language):
    progress(3,'检查内嵌字幕轨道')
    result=subprocess.run([FF,'-nostdin','-hide_banner',*INPUT,'-i',str(path)],capture_output=True,creationflags=HIDE)
    info=result.stderr.decode('utf8','replace')
    tracks=[]
    for m in re.finditer(r'Stream #0:(\d+)([^:\n]*): Subtitle: ([^\n]+)',info):
        num,tag,codec=m.groups()
        if any(x in codec for x in ['pgs','dvd_subtitle','dvb_subtitle','xsub']):continue
        lang='zh' if re.search(r'\((?:chi|zho|zh|chs|cht|cmn)',tag,re.I) else 'en' if re.search(r'\((?:eng|en)',tag,re.I) else 'und'
        tracks.append((num,lang,'(default)' in codec,'(forced)' in codec))
    tracks.sort(key=lambda t:(t[3],t[1]!=('zh' if language=='auto' else language),not t[2]))
    for num,lang,_,_ in tracks:
        progress(4,'读取内嵌字幕轨道 '+num)
        try:
            data=run(*INPUT,'-i',path,'-map','0:'+num,'-c:s','srt','-f','srt','pipe:1')
            if len(data)>12000000:continue
            if speech.parse(data,10**8):
                (folder/'embedded.srt').write_bytes(data)
                return
        except (ValueError,UnicodeError):continue

def bounds(value):
    try:a,b,c,d=map(float,value.split(','))
    except (ValueError,AttributeError):raise ValueError('请先框选字幕区域')
    if not (0<=a<c<=1 and 0<=b<d<=1 and c-a>=.08 and d-b>=.025):raise ValueError('请扩大字幕区域')
    return a,b,c,d

def key(s):
    return ''.join(re.findall(r'[\w]',s.lower()))

def normal(s):
    return re.sub(r'(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff，。？！、])','',s).strip()

async def frame_reader(language):
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    from winrt.windows.storage.streams import DataWriter
    from winrt.windows.graphics.imaging import SoftwareBitmap,BitmapPixelFormat
    import winrt.windows.foundation.collections
    engine=OcrEngine.try_create_from_language(Language('en-US' if language=='en' else 'zh-Hans-CN')) or OcrEngine.try_create_from_user_profile_languages()
    if not engine:raise RuntimeError('未安装 Windows OCR 语言包')
    async def read(pixels):
        h,w=pixels.shape
        with DataWriter() as writer, SoftwareBitmap(BitmapPixelFormat.GRAY8,w,h) as bitmap:
            writer.write_bytes(pixels.tobytes())
            bitmap.copy_from_buffer(writer.detach_buffer())
            result=await engine.recognize_async(bitmap)
            rows=[]
            for line in result.lines:
                boxes=[word.bounding_rect for word in line.words]
                if not boxes:continue
                l=min(b.x for b in boxes);r=max(b.x+b.width for b in boxes)
                y=min(b.y for b in boxes);bottom=max(b.y+b.height for b in boxes)
                text=normal(line.text)
                if key(text):rows.append((text,(y+bottom)/2,(l+r)/2/w,bottom-y))
            return sorted(rows,key=lambda x:x[1])
    return read

def shape(path,region):
    info=subprocess.run([FF,'-hide_banner','-i',str(path)],capture_output=True,creationflags=HIDE).stderr.decode(errors='replace')
    m=re.search(r'Video: [^\n]*?(\d{2,5})x(\d{2,5})(?:[ ,\[])',info)
    w,h=map(int,m.groups()) if m else (1280,720)
    a,b,c,d=region
    ratio=w*(c-a)/max(1,h*(d-b))
    width=min(1440,max(640,int(w*(c-a))),max(64,int(800*ratio)))
    height=max(32,min(800,round(width/ratio)))
    return width,height,f'crop=iw*{c-a:.6f}:ih*{d-b:.6f}:iw*{a:.6f}:ih*{b:.6f},scale={width}:{height},format=gray'

def anchor(samples,h):
    candidates=[(i,t,y,ht) for i,rows in enumerate(samples) for t,y,x,ht in rows
                if .31<x<.69 and 3<=len(key(t))<=90 and ht>=10 and y>=.14*h and not key(t).isdigit()]
    best=None
    for _,_,y,ht in candidates:
        near=[r for r in candidates if abs(r[2]-y)<=max(7,ht*.45)]
        counts=Counter(key(r[1]) for r in near)
        unique=set(counts)
        hits=len({r[0] for r in near})
        if len(unique)<2 or hits<max(2,math.ceil(len(samples)*.18)):continue
        if len(samples)>=9 and (len(unique)<max(3,.42*hits) or max(counts.values())>.55*hits):continue
        score=hits+len(unique)*2+y/h
        if not best or score>best[0]:best=(score,y,ht)
    return best[1:] if best else None

async def scan(path,duration,opt,progress):
    manual=opt.get('captionMode')=='region'
    region=bounds(opt.get('box','')) if manual else (0,.68,1,1)
    w,h,vf=shape(path,region)
    read=await frame_reader(opt.get('lang','auto'))
    def image(raw):return np.frombuffer(raw,dtype=np.uint8).reshape(h,w)
    if not manual:
        samples=[]
        n=min(16,max(5,math.ceil(duration/3)))
        for i in range(n):
            progress(65+int(4*i/n),f'查找画面字幕 {i+1}/{n}')
            data=run('-ss',f'{duration*(i+.45)/n:.3f}','-i',path,'-an','-vf',vf,'-frames:v','1','-f','rawvideo','pipe:1')
            if len(data)==w*h:samples.append(await read(image(data)))
        band=anchor(samples,h)
        if not band:return []
        y,ht=band
    rate=3
    rows=[]
    previous=None
    last_text=''
    for i,data in enumerate(stream(path,w*h,'-an','-vf',f'fps={rate}:start_time=0,'+vf,'-f','rawvideo')):
        t=round(i/rate,3)
        if t>=duration:break
        if i%3==0:progress(69+int(t/duration*27),f'读取画面字幕 · {int(t)} 秒 · {len(rows)} 条')
        frame=image(data)
        area=frame if manual else frame[max(0,int(y-ht)):int(y+ht+1)]
        if previous is None or i%6==0 or np.count_nonzero(np.abs(area.astype(np.int16)-previous)>32)>area.size*.003:
            top=0 if manual else max(0,int(y-ht*1.6))
            bottom=h if manual else min(h,math.ceil(y+ht*1.6))
            lines=await read(frame[top:bottom])
            if not manual:
                lines=[r for r in lines if abs(r[1]+top-y)<max(ht*.75,9) and .24<r[2]<.76]
            last_text=' '.join(r[0] for r in lines).strip()
            previous=area.copy()
        text=last_text
        k=key(text)
        if not k or (not manual and len(k)<2):continue
        end=min(duration,round((i+1)/rate,3))
        if rows and t-rows[-1]['end']<.36:
            prev=key(rows[-1]['text'])
            if k==prev or (len(k)>14 and not re.search(r'\d',k+prev) and difflib.SequenceMatcher(None,k,prev).ratio()>.95):
                rows[-1]['end']=end
                continue
        rows.append(dict(start=t,end=end,text=text))
    rows=[r for r in rows if r['end']-r['start']>=.55]
    if not manual and len({key(r['text']) for r in rows})<2:return []
    if not manual and duration>45 and (len(rows)<duration/18 or sum(r['end']-r['start']>16 for r in rows)>.25*len(rows)):return []
    return rows

def resolve(folder,d,opts,progress):
    mode=opts.get('captionMode','auto')
    track=folder/'embedded.srt'
    cues=[]
    source='无字幕'
    if mode=='auto' and track.exists():
        try:
            cues=speech.parse(track.read_bytes(),d['duration'])
            if cues:source='内嵌字幕'
        except ValueError:pass
    if not cues and mode!='voice':
        try:
            cues=asyncio.run(scan(folder/'video.mp4',d['duration'],opts,
                lambda p,msg:progress(65+int((p-65)*.49),msg)))
            if len(cues)>60000:raise ValueError('字幕过多，请分段处理')
            if cues:source='画面字幕'
            elif mode=='region':d['warning']+=' 框选区域内没有识别到持续显示的字幕。'
        except InterruptedError:raise
        except Exception as exc:
            cues=[]
            d['warning']+=' 画面字幕检测失败：'+str(exc)[:160]
    for c in cues:c['origin']=source
    d['voice']=[]
    if d['wave']:
        decode=opts.get('asr',True) and (not cues or opts.get('fillGaps',True))
        progress(81,'检查字幕覆盖' if cues else '检测语音')
        try:
            path=folder/'video.mp4'
            language=opts.get('lang','auto')
            if cues:
                speech.transcribe(path,d['duration'],lambda p,s:progress(81+int((p-66)*.25),s),
                                  language,voice=d['voice'],decode=False)
                if opts.get('verifyVoice',False) and opts.get('asr',True):
                    progress(85,'独立听写 · 仅供字幕交叉校验')
                    try:
                        d['voiceCheck']=speech.transcribe(path,d['duration'],lambda p,m:progress(85+int((p-66)*.12),'交叉校验 · '+m),language)
                    except InterruptedError:raise
                    except Exception as err:d['warning']+=' 校验听写失败 '+str(err)[:120]
                limit=float(opts.get('gapMin',6))
                if not 3<=limit<=90:raise ValueError('补听间隔应为 3 至 90 秒')
                report=speech.assess_gaps(cues,d['duration'],d['voice'],limit)
                d['gapReport']=report
                allowed=[r for r in report if r['reason']=='疑似漏字幕']
                extra=[]
                if decode and allowed:
                    progress(89,f'检测到 {len(allowed)} 处疑似遗漏，正在补听')
                    protected=cues+[r for r in report if r['reason']!='疑似漏字幕']
                    extra=speech.transcribe(path,d['duration'],lambda p,s:progress(89+int((p-66)*.25),s),
                                            language,existing=protected)
                    for x in extra:
                        x['origin']='补听'
            else:
                extra=speech.transcribe(path,d['duration'],lambda p,s:progress(81+int((p-66)*.51),s),
                                        language,voice=d['voice'],decode=decode)
        except InterruptedError:raise
        except Exception as exc:
            if not cues and decode:raise
            d['warning']+=' 语音分析未完成：'+str(exc)[:150]
            extra=[]
            d.pop('voice',None)
        if not cues and decode:source='本地听写' if extra else '未检测到语音'
        cues=sorted(cues+extra,key=lambda r:r['start'])
    if len(cues)>60000:raise ValueError('字幕超过 60000 条，请分段处理。')
    return cues,source
