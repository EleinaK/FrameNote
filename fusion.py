"""Time-aligned evidence. Never changes caption text or invents missing sources."""
import bisect,re
from collections import Counter

TITLE='基于多模态信息融合的会议及授课类视频解析与笔记生成系统——FrameNote'
VERSION='4.2'
def norm(text):
    return ''.join(re.findall(r'[a-z0-9\u3400-\u9fff]',text.lower()))

def match(a,b):
    """Locate a unique, equal-length near match using exact substring anchors."""
    n=len(a)
    if n<4 or n>120 or n>len(b):return ''
    if a in b:return a
    errors=1 if n<18 else 2
    # With <=k substitutions one of k+1 disjoint parts must be exact.
    starts=set()
    for part in range(errors+1):
        i,j=n*part//(errors+1),n*(part+1)//(errors+1)
        pos=b.find(a[i:j])
        while pos>=0:
            if 0<=pos-i<=len(b)-n:starts.add(pos-i)
            if len(starts)>80:return ''
            pos=b.find(a[i:j],pos+1)
    found={b[i:i+n] for i in starts if sum(x!=y for x,y in zip(a,b[i:i+n]))<=errors}
    return found.pop() if len(found)==1 else ''

def replacement(text,target):
    chars=list(text)
    indices=[i for i,x in enumerate(chars) if norm(x)]
    if len(indices)!=len(target):return ''
    for i,ch in zip(indices,target):
        old=chars[i]
        if old.lower()==ch:continue
        if old.isascii() or ch.isascii() or old in '不无未非否没零一二三四五六七八九十百千万亿' or ch in '不无未非否没零一二三四五六七八九十百千万亿':return ''
        chars[i]=ch
    return ''.join(chars)

def attach(d,cues):
    frames=[r for r in d['rows'] if not r.get('manual')]
    screens=[norm(r.get('text',''))[:1800] for r in frames]
    times=[r['start'] for r in frames]
    checks=d.get('voiceCheck',[])
    ends=[x['end'] for x in checks]
    voice=d.get('voice',[])
    voiceends=[x[1] for x in voice]
    counts=Counter()
    for c in cues:
        a,b=c['start'],c['end']
        src=c.get('origin',d.get('source','字幕'))
        c.pop('hint',None)
        start=bisect.bisect_right(times,a)-1
        page=screens[start] if start>=0 and a<frames[start].get('end',d['duration']) else ''
        key=norm(c['text'])
        screen=match(key,page)
        independent=src not in ('本地听写','补听') and d.get('captionOrigin') in ('内嵌字幕','画面字幕')
        heard=[]
        if independent:
            for j in range(bisect.bisect_right(ends,a),len(checks)):
                x=checks[j]
                if x['start']>=b:break
                if min(x['end'],b)-max(x['start'],a)>=.35*min(b-a,x['end']-x['start']):
                    heard.append(x['text'])
                if len(heard)>=12:break
        audio=match(key,norm(''.join(heard))[:1200])
        sec=0.
        for j in range(bisect.bisect_right(voiceends,a),len(voice)):
            left,right=voice[j]
            if left>=b:break
            sec+=max(0,min(b,right)-max(a,left))
        # A burned-in caption may be inside the same OCR image. Don't count it twice.
        separate=d.get('captionOrigin')!='画面字幕' and src!='画面字幕'
        values=[x for x in (screen if separate else '',audio) if x]
        # A one-character difference in a short term is too weak on its own.
        if len(key)<8 and len(values)<2:values=[x for x in values if x==key]
        diff=[x for x in values if x!=key]
        decision='缺少可比文字'
        propose=''
        if values:
            counts['comparable']+=1
            if not diff:
                decision='文字一致'
                counts['agree']+=1
            elif len(values)==2 and screen==audio:
                decision='两路对照一致'
                propose=replacement(c['text'],screen)
                counts['consensus']+=1
            elif len(values)==2 and key in values:
                decision='原文有佐证'
            elif len(values)==2:
                decision='来源冲突'
            else:
                decision='用字待核对'
            if diff:
                counts['different']+=1
                c['hint']=diff[0]
        if separate and screen and screen in values:
            counts['ocrPairs']+=1
            counts['ocrEqual']+=int(screen==key)
        c['fusion']=dict(screen=screen,audio=audio,spoken=round(sec,2) if 'voice' in d else None,
                         heard=' '.join(heard)[:240],decision=decision,proposal=propose,
                         independentScreen=separate)
    return dict(counts)
