"""Local offline transcription and subtitle interchange."""
from engine import HERE,stream,workers
import re,html,math
import numpy as np

def token_clock(result,text,duration):
    # SenseVoice returns token starts relative to the left-padded waveform.
    cursor=0
    marks=[]
    for token,t in zip(result.tokens,result.timestamps):
        token=token.replace('▁','').strip()
        if not token:continue
        i=text.find(token,cursor,cursor+len(token)+6)
        if i<0:continue
        marks.append([i,round(min(duration,max(0,t-.2)),3)])
        cursor=i+len(token)
    return marks if cursor>=len(text)*.8 else []

def gaps(start,end,covered):
    """Yield only uncovered intervals in a VAD segment, including partial overlaps."""
    import bisect
    i=max(0,bisect.bisect_right(covered,(start,float('inf')))-1)
    while i<len(covered) and covered[i][0]<end:
        a,b=covered[i]
        if a>start:yield start,a
        start=max(start,b)
        if start>=end:return
        i+=1
    if end>start:yield start,end

def union(cues):
    result=[]
    for c in sorted(cues,key=lambda c:c['start']):
        a,b=c['start'],c['end']
        if result and a<=result[-1][1]:result[-1]=(result[-1][0],max(b,result[-1][1]))
        else:result.append((a,b))
    return result

def assess_gaps(existing,duration,voice,minimum=6.0):
    # Length and detected speech provide evidence for possible missing captions, not relevance.
    spans=union(existing)
    results=[]
    i=0
    for a,b in gaps(0,duration,spans):
        if b-a<.001:continue
        while i<len(voice) and voice[i][1]<=a:i+=1
        j=i
        seconds=0.
        while j<len(voice) and voice[j][0]<b:
            seconds+=max(0,min(b,voice[j][1])-max(a,voice[j][0]))
            j+=1
        target=min(8.,max(3.,(b-a)*.35))
        why='短间隔' if b-a<minimum else '语音不足' if seconds<target else '疑似漏字幕'
        results.append(dict(start=round(a,3),end=round(b,3),spoken=round(seconds,3),required=round(target,3),reason=why))
    return results

def transcribe(path,duration,progress,lang='auto',existing=(),voice=None,decode=True):
    import sherpa_onnx as so
    base=HERE/'models'
    for f in ('silero_vad.onnx','tokens.txt','model.int8.onnx'):
        if not (base/f).is_file():raise ValueError('找不到本地模型 '+f)
    cfg=so.VadModelConfig()
    cfg.silero_vad.model=str(base/'silero_vad.onnx')
    cfg.silero_vad.min_silence_duration=.72
    cfg.silero_vad.max_speech_duration=12
    cfg.silero_vad.threshold=.4
    vad=so.VoiceActivityDetector(cfg,buffer_size_in_seconds=60)
    rec=None
    covered=union(existing)
    rows=[]
    def consume():
        nonlocal rec
        while not vad.empty():
            seg=vad.front
            x=np.array(seg.samples,dtype=np.float32)
            start=seg.start/16000
            end=min(duration,start+len(x)/16000)
            vad.pop()
            if end<=start:continue
            if voice is not None:voice.append([round(start,3),round(end,3)])
            if not decode:continue
            for a,b in gaps(start,end,covered):
                if covered and b-a<.65:continue
                if rec is None:
                    rec=so.OfflineRecognizer.from_sense_voice(model=str(base/'model.int8.onnx'),
                        tokens=str(base/'tokens.txt'),num_threads=workers(),language=lang,use_itn=True)
                audio=x[round((a-start)*16000):round((b-start)*16000)]
                stream_in=rec.create_stream()
                stream_in.accept_waveform(16000,np.pad(audio,(3200,6400)))
                rec.decode_stream(stream_in)
                result=stream_in.result
                text=re.sub(r'<\|.*?\|>','',result.text).strip()
                if text and round(a,3)<round(b,3):
                    rows.append(dict(start=round(a,3),end=round(b,3),text=text,
                        origin='补听' if covered else '本地听写',clock=token_clock(result,text,b-a)))
    for i,block in enumerate(stream(path,1024,'-vn','-ac','1','-ar','16000','-f','s16le')):
        vad.accept_waveform(np.frombuffer(block.ljust(1024,b'\0'),'<i2').astype(np.float32)/32768)
        consume()
        if i%64==0:progress(66+min(31,int(31*i*.032/duration)),('检查语音覆盖' if not decode else '缺口补听' if covered else '本地听写')+f' · {len(rows)} 条')
    vad.flush()
    consume()
    return rows

def stamp(t,comma=False):
    ms=round(t*1000)
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}'+(',' if comma else '.')+f'{ms%1000:03}'

def subs(rows,kind):
    if not rows:raise ValueError('暂无字幕，可先听写或导入 SRT / VTT')
    if kind=='txt':return '\n'.join(f"[{stamp(r['start'])}] {r['text']}" for r in rows)
    out=['WEBVTT\n'] if kind=='vtt' else []
    for i,r in enumerate(rows,1):
        text=html.escape(r['text'],quote=False)
        out.append(f"{i}\n{stamp(r['start'],kind=='srt')} --> {stamp(r['end'],kind=='srt')}\n{text}\n")
    return '\n'.join(out)

def validate(rows,dur):
    cleaned=[]
    if not isinstance(rows,list) or len(rows)>60000: raise ValueError('字幕数量超出范围')
    for r in rows:
        a,b=round(float(r['start']),3),round(float(r['end']),3)
        s=' '.join(r['text'].split())
        if not (0<=a<b<=dur+.002 and s and len(s)<=4000):
            raise ValueError('请检查字幕起止时间或空白文本，第 %s 条'%(len(cleaned)+1))
        cleaned.append(dict(start=a,end=b,text=s))
    return sorted(cleaned,key=lambda r:r['start'])

def parse(raw,dur):
    try: text=raw.decode('utf-8-sig')
    except UnicodeDecodeError:text=raw.decode('gb18030')
    def sec(s):
        nums=s.replace(',','.').split(':')
        return sum(float(n)*60**i for i,n in enumerate(reversed(nums)))
    rows=[]
    pat=r'((?:\d+:)?\d{1,2}:\d{2}[.,]\d{1,3})'
    for part in re.split(r'\n\s*\n',text.replace('\r','').strip()):
        m=re.search(pat+r'\s*-->\s*'+pat+r'[^\n]*\n(.+)',part,re.S)
        if not m:continue
        a,b=sec(m[1]),min(sec(m[2]),dur)
        s=html.unescape(re.sub('<[^>]*>','',m[3])).strip()
        if a<b and s:rows.append(dict(start=a,end=b,text=s))
    if not rows: raise ValueError('没有找到视频时长内的有效 SRT / VTT 字幕')
    return validate(rows,dur)


