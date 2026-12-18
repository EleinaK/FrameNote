"""Thin adapter for lesson-wide summaries. Other scopes keep the original writer."""
from pathlib import Path
import time,re
from stages import prepare,review,stop_if

def title_for(d):
    name=Path(d.get('name') or '授课内容').name
    name=re.sub(r'\.(?:mp4|mkv|mov|avi|webm|m4v)$','',name,flags=re.I)
    return re.sub(r'^\d+\.\s*','',name).strip() or '授课内容'

def material(rows):
    # Ignore repeated slide mastheads only if multiple distinct slides share
    # a delimited prefix. Keep the original slide text in the evidence.
    from collections import Counter
    from fact15 import grams
    import bisect
    speech=[r for r in rows if r['kind']=='字幕']
    times=[r['t'] for r in speech]
    slides=[r['text'] for r in rows if r['kind']=='课件']
    pattern=re.compile(r'^(.{2,40}?\s+[/|｜]\s+[A-Za-z][A-Za-z0-9 ]{2,35}\s+)(?=[一-龥])')
    prefixes=Counter(m[1] for s in set(slides) if (m:=pattern.match(s)))
    result=[]
    for r in rows:
        if r['kind']!='课件':
            result.append(r);continue
        text=r['text'];match=pattern.match(text)
        if match and prefixes[match[1]]>=3:text=text[match.end():]
        # Prefer nearby spoken material over near-identical OCR lines.
        start=bisect.bisect_left(times,r['t']-4)
        end=bisect.bisect_right(times,min(r['end']+2,r['t']+15))
        tokens=grams(text)
        if speech and len(tokens)>=8 and any(len(tokens&grams(z['text']))/len(tokens)>=.64 for z in speech[start:end]):
            continue
        result.append(dict(r,text=text,original=r['text']))
    return result

def build(d,spec,stop,progress,writer):
    begin=time.monotonic()
    rows=[dict(t=t,end=end,text=s,kind=kind) for t,end,s,kind in spec['rows']]
    rows=material(rows)
    starts=[c['t'] for c in d['chapters']]
    duration=spec['b'];title=title_for(d)
    progress(8,'提取各章知识点')
    prep=prepare(title,rows,duration,starts,stop)
    stop_if(stop)
    cpu=writer.threads()
    n=len(prep['sections'])
    used=sum(p['used'] for sec in prep['sections'] for p in sec['points'])
    progress(32,'归纳整讲 · 已选 %d 条要点'%used,dict(threads=cpu))
    free=writer.ram()
    if free is not None and free<1450:raise ValueError('可用内存低于 1450 MiB，请关闭其他程序后重试。')
    output=writer.run(writer.EXE,writer.MODEL,prep['prompt'],'staged',stop)
    stop_if(stop)
    progress(85,'比对语义与关键条件')
    reviewed=review(prep,output['text'],output['ended'],title,rows,duration,stop)
    stop_if(stop)
    flags=[]
    if not output['ended']:flags.append('输出达到长度上限')
    if any(x['notes'] for x in reviewed['claims']):flags.append('部分语句待核对')
    if not reviewed['text']:flags.append('没有可直接显示的完整句子')
    parts=[]
    for sec in reviewed['sections']:
        if not sec['points']:continue
        parts.append(dict(start=sec['start'],end=sec['end'],text='第 %d 章'%sec['number'],
                    warnings=[],evidence=[dict(t=v['t'],end=v['end'],src=v['kind'],text=v['raw']) for v in sec['points']]))
    final=reviewed.pop('text') or '请查看下方的章节要点和待核对原文。'
    reviewed['version']=3
    reviewed['adapter']=dict(sha256=writer.ADAPTER_HASH,scale=writer.STRENGTH) if writer.ACTIVE else None
    return dict(scope='-1',start=0,end=duration,mode='lesson',generated=final,text=final,
                edited=False,parts=parts,source=writer.nt.source(spec['rows']),model='Qwen2.5 1.5B · '+('R3 专项微调' if writer.ACTIVE else '基础模型'),
                seconds=round(time.monotonic()-begin,1),peakMiB=output['peakMiB'],warnings=flags,
                threads=cpu,reused=0,blocks=[],stage=reviewed)
