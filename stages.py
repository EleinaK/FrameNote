"""One CPU generation per lecture. No lookup by course title, chapter ID or test split."""
import re, math, bisect, collections
from fact15 import clean, flat, grams, sanitize, candidates, DEFINE, COND, NOISE, QUIZ, EXAMPLE
from lesson_points import choose, arrange

VERSION='flow-offline-4'
def stop_if(stop):
    if stop is not None and stop.is_set(): raise InterruptedError('总结已取消')

TRANSITION=r'接下来|本节课|首先|我们再来|我们再看|第二[个点]|第[三四五][个点]|下面|最后|再来看|另外|我们接着'
QUIZ_START=QUIZ+r'|下列选项|下面哪|如下描述|来做一道题|哪个说法|答案是[ABCD]'
SIGNAL=r'归纳|总结|注意|必须|应该|允许|不能|要求|不支持|才会|保证|至少|至多|分别是|依次是|默认|前提|需要|不同|意义|不可以|原因|条件是|用途|等于|表示|作用|是指|指的就是|称为|指的是|定义|用于|区别|因此|也就是说|只要|如果.{1,35}就|不会|不仅|而且|除了|否则|方式有|分为|分别为'
NOISE2=r'看到[了没]|大家看|怎么办|怎么写|这么写|来试|对不对|这个图|命名为|我先|我现在|这边|是不是|运行一下|点一下|什么呢|这个时候|点击|右键|鼠标|问题吧|应该怎么|看好了|请问|为什么呢|要求我们|如下|小明|你看|讲解一下'
def partition(rows,duration,starts=None):
    if starts is not None:
        return sorted({0.0}|{float(v) for v in starts if 0<float(v)<duration})
    cuts=[0.]
    # Fallback for a plain subtitle file. Prefer topic shifts and pauses to hard cuts.
    for i,z in enumerate(rows):
        if i==0:continue
        t=z['t'];age=t-cuts[-1]
        if duration-t<23 or age<42:continue
        prev=rows[i-1]
        if (re.search(TRANSITION,z['text'][:18]) or t-prev.get('end',prev['t'])>=9
            or age>170 and (re.search(r'[。？！?!]$',prev['text']) or age>210)):
            cuts.append(t)
    return cuts

def lexical(s):
    return set(re.findall('[a-z][a-z_0-9]{1,}',s.lower()))
def similarity(a,b):
    return len(a&b)/max(1,math.sqrt(len(a)*len(b)))

def prepare(title,rows,duration,starts=None,stop=None,variant='concise'):
    from compact18 import paired,condensed
    picker=paired if variant=='concise' else choose
    if not rows or not math.isfinite(duration) or duration<=0:raise ValueError('没有有效的时间轴或讲稿')
    cuts=partition(rows,duration,starts)
    groups=[[] for _ in cuts];skip=set()
    counts=collections.Counter()
    quiz=False
    for x in rows:
        t=x['t']
        if not math.isfinite(t) or not 0<=t<duration:continue
        i=bisect.bisect_right(cuts,t)-1
        if t>.60*duration and re.search(QUIZ_START,x['text']):quiz=True
        if quiz and re.search('本节总结|本课总结|最后总结|我们继续|我们接着讲|接下来讲解',x['text']):quiz=False
        if quiz:
            skip.add(i);continue
        groups[i].append(x);counts.update(grams(x['text']))
    if variant=='concise' and (len(rows)>=6 or (len(rows)>=3 and sum('。' in r['text'] for r in rows)<len(rows)/2)):
        from lecture_flow import rank_windows, select
        chapters=[]
        for i,(a,b,part) in enumerate(zip(cuts,cuts[1:]+[duration],groups)):
            stop_if(stop)
            found=rank_windows(part,i+1,title,stop)
            for p in found:p['end']=min(p['end'],b)
            reason='已跳过随堂题' if i in skip else '讲解文字不足'
            chapters.append(dict(start=a,end=b,number=i+1,reason='' if found else reason,points=found))
        bundle=select(chapters,title)
        if bundle:
            return dict(sections=chapters,material=bundle[0],prompt=bundle[1],flow=True)
    sections=[];points=[]
    for i,(a,b,part) in enumerate(zip(cuts,cuts[1:]+[duration],groups)):
        stop_if(stop)
        found=picker(title,part,a,b,counts)
        for rank,z in enumerate(found):
            z.update(chapter=i+1,rank=rank,used=False)
            points.append(z)
        reason='已跳过随堂题' if i in skip else '讲解文字不足'
        sections.append(dict(start=a,end=b,number=i+1,reason='' if found else reason,points=sorted(found,key=lambda p:p['t'])))
    if not points:raise ValueError('没有找到可用的讲解，请检查字幕。')
    material,prompt=(condensed if variant=='concise' else arrange)(points,title)
    return dict(sections=sections,material=material,prompt=prompt)

# Only infer a possible omission. Word overlap alone never proves a claim true.
STOP=('这里','这个','那个','然后','可以','我们','这样','一个','就是','什么','一些','那么','觉得','那个','怎么','的话','比如','通过','一下','大家','知道','应该','需要','时候','它的','所以','使用','进行','来看','这个','课程','非常','操作','当中','同学','还是','的话','没有问题','数据的','你看','我说','很多','今天','本节','接着')
def terms(s):
    for token in STOP:s=s.replace(token,' ')
    return set().union(*(grams(chunk) for chunk in re.findall(r'[一-龥]{2,}',s)))|lexical(s)|set(re.findall(r'\d+(?:\.\d+)?',s))

def normalize(s):
    s=re.sub(r'(?m)^[ \t#*]*(?:课题|标题|课程名称)[：:].*$', '',s)
    s=re.sub(r'(?m)^\s*(?:[-*•·]|(?:结论|要点|重点|知识点)?[一二三四五六七八九0-9]+[.、:：）])\s*','',s)
    s=re.sub(r'(?m)^\s*(?:课程总结|本课核心知识|总结|核心概念|核心知识|关键条件|操作条件|使用方法|概念|操作步骤|结论|笔记)[：:]\s*','',s)
    s=re.sub(r'(?m)^\s*(?:核心概念|工作原理|实际用法|实际用途|条件|原理|用法|知识点)[：:]\s*','',s)
    return s.replace('**','').replace('— —','').strip()

def coverage(points,lines,title):
    # Downweight terms common to most chapters. Novel numbers and explicit
    # conditions need additional evidence beyond a shared topic.
    corpus=[terms(p['s']) for p in points]
    df=collections.Counter(x for doc in corpus for x in doc)
    subject=terms(title)
    def w(t):
        return (1+math.log((len(points)+1)/(1+df[t])))*(.35 if t in subject else 1)*(1.65 if t.isascii() else 1)
    matches=[terms(x) for x in lines]
    target=set().union(*matches)
    for p,doc in zip(points,corpus):
        def score(v):return sum(w(x) for x in sorted(v))
        shared=doc&target
        recall=score(shared)/max(1,score(doc))
        closest=max((score(doc&a)/max(1,math.sqrt(score(doc)*score(a))) for a in matches),default=0.)
        # A repeated formulation shared by every point is not a match
        # for the distinct subject of a given sentence.
        if len(points)>=3 and shared and all(df[t]==len(points) for t in shared) and doc-shared:
            shared=set();recall=closest=0
        p['overlap']=round(max(recall,closest),3)
        p['overlapTerms']=sorted(shared,key=lambda t:(-w(t),t))[:6]
        p['status']='weak' if not shared or p['overlap']<.16 else 'partial' if p['overlap']<.30 else 'match'
        # A distinctive omitted qualifier can matter even with terminology overlap.
        p['qualifiers']=[]
        for pattern in ['默认','至少','至多','必须','不允许','不能','不支持','不会','只有','禁止','否则','除非','从零开始']:
            if pattern in p['s'] and not any(pattern in s and terms(s)&doc for s in lines):
                p['qualifiers'].append(pattern)
        if p['status']=='match' and p['qualifiers']:p['status']='partial'
    return points

def review(prep,text,ended,title,rows,duration,stop=None):
    from verify16 import verify,versions
    from copy import deepcopy
    stop_if(stop)
    sections=deepcopy(prep['sections'])
    points=[z for a in sections for z in a['points']]
    model=normalize(text)
    if not model:raise ValueError('未生成可用的总结，请重试或检查字幕。')
    verdict=verify(model,ended,title,points,rows,duration)
    stop_if(stop)
    from relation_guard import Guard
    guard=Guard(rows,title,duration)
    from lecture_check import Screen
    screen=Screen(rows,title)
    from meaning import Index,inspect_statement,crosscheck
    kept=[];sources=[];dropped=0;ids=[]
    index=Index(points,[c['text'] for c in verdict['claims']],stop)
    for j,c in enumerate(verdict['claims']):
        stop_if(stop)
        s=c['text'];notes=c['notes']
        # Compare equivalent forms of a zero-based index before rejecting an invented number.
        if re.search(r'从(?:第)?0(?:开始|条|位|算起)',s) and re.search('从第?零(?:开始|条|位|算起)',guard.full) and not re.search(r'[1-9]',s):
            notes[:]=[n for n in notes if '数值' not in n]
        hard=any(re.search('没有结束|不同的数值|相反|未直接写|没有直接给出数值|同一讲|未找到相同数值|标题或指令|长数字|上节回顾|默认行为|肯定或否定|可能把示例',x) for x in notes)
        reason=inspect_statement(c,j,index)
        explicit,ref=guard.check(s)
        if explicit:
            reason=explicit
            if not c['replacement']:c['replacement']=guard.replacements(s,reason,ref)
            if ref:c['aligned']=dict(t=ref['t'],s=ref.get('original',ref['text']))
        if reason:
            notes.append(reason)
            if reason!='与章节要点的对应较弱' or c['score']<.15:hard=True
        if any(term in s and not any(term in r['text'] for r in rows) for term in ('光圈','快门','景深','拖影','焦距','进光量')):
            hard=True;notes.append('可能混入格式示例')
        if re.search('不需要|无须|不必|无法|禁止|不得|必须|自动匹配|不会|不能',s) and c['score']<.16 and c.get('similarity',0)<.64:
            notes.append('限定性结论缺少直接依据')
            hard=True
        if '必须' in s and '所有' in s and c['score']<.20 and not any('必须' in p['s'] and '所有' in p['s'] for p in points):
            notes.append('全称断言缺乏直接依据')
            hard=True
        if c['score']<.055 and c['match']<.12:hard=True
        risk=screen.risk(s)
        if risk:
            hard=True
            notes.append(risk)
            c['replacement']=[]
        elif screen.supported_number(s,c['nearest']):
            notes[:]=[n for n in notes if '数值' not in n]
            if not notes and (ended or j<len(verdict['claims'])-1):hard=False
        if c['replacement']:
            c['replacement']=[r for r in c['replacement'] if not screen.risk(r['s'])]
            for ref in c['replacement']:
                quote=('【讲稿摘录】' if ref.get('cleaned') else '【讲稿原文】')+ref['s']
                if not quote.endswith(('。','！','？','!','?')):quote+='。'
                if quote not in kept:kept.append(quote)
            hard=True
        # Remove a repeated statement only when qualifiers and numbers are unchanged.
        def keys(t):
            return re.findall(r'不|未|无|不会|不能|必须|只有|至少|至多|默认|[0-9]+|之前|之后|左|右|增加|降低|删除|保留|[<>]',t)
        repeated=any(keys(x)==keys(s) and lexical(x)==lexical(s) and
                     (similarity(grams(s),grams(x))>.82 or (len(flat(s))>7 and flat(s) in flat(x))) for x in kept)
        if not repeated and not hard:
            for x in kept:
                if keys(s)!=keys(x) or lexical(x)!=lexical(s):continue
                # A repeated bound must refer to the same operands.
                a=re.search(r'(?:至少|至多).{6,}',flat(s))
                if a and a[0] in flat(x) and similarity(grams(s),grams(x))>.69:
                    repeated=True
                    break
        c['action']='duplicate' if repeated else 'quote' if c['replacement'] else 'check' if hard else 'keep'
        if repeated:dropped+=1
        if not hard and not repeated:
            ids.append(j)
            kept.append(s if s[-1] in '。！？!?.；' else s+'。')
        sources.append(dict(text=s,notes=notes,action=c['action'],nearest=c.get('aligned',c['nearest']) if reason else c['nearest'],replacement=c['replacement']))
    coverage(points,kept,title)
    # Include any verbatim replacements in coverage only as direct evidence.
    reminders=crosscheck(points,index,ids,title)
    if prep.get("flow"):screen.supplements(points,kept,sources)
    for p in points:
        if any(p['s'] in t or p['raw'].strip('。')==t[6:].strip('。') for t in kept if t.startswith(('【讲稿原文】','【讲稿摘录】'))):
            p.update(status='match',why='讲稿原文',qualifiers=[])
    reminders=[p for p in reminders if p['status']!='match']
    return dict(text=''.join(kept),sections=sections,reminders=reminders,claims=sources,
                duplicates=dropped+len(verdict['dups']),count=len(points),used=sum(p['used'] for p in points),
                weak=sum(p['status']=='weak' for p in points),partial=sum(p['status']=='partial' for p in points),
                ended=ended,original=text,semantic=index.ready)
