"""Additional diagnostic checks on the *whole* local transcript. No model or labels."""
from audit15 import *
from copy import deepcopy

def versions(s):
    # Preserve version numbers even when adjacent to an identifier, e.g. X2.3.
    return set(re.findall(r'\d+(?:\.\d+)+',s))|numbers(s)
def duplicates(s):
    """Recognise an explicit verb/object relation. Never guess from a command name."""
    for m in re.finditer(r'(?<![a-z])([a-z][a-z0-9_]{1,}(?:\s+(?:all|distinct))?)(?![a-z])([^。；a-z]{0,34}?)(不会|不再|不|会|)(剔除|移除|去掉|去除|排除|保留|保有|留下|包含)([^，。；]{0,13})重复',s,re.I):
        if re.search(r'[a-z]{2,}',m[2],re.I):continue
        yield m[1].upper(), (m[4] in ('保留','保有','留下','包含')) ^ m[3].startswith('不')
def enumeration(s):
    for m in re.finditer(r'([2-9二三四五六七八九])(?:种|个|项|类|大)([\u4e00-\u9fff]{2,12})',s):
        n=m[1];n=int(n) if n.isdigit() else '零一二三四五六七八九'.index(n)
        yield n,m[2]
def extra_review(review,title,facts,rows,duration):
    result=deepcopy(review)
    all_seen=versions(title+'\n'+evidence(facts))
    reference=[];hist=[];present=set()
    for i,x in enumerate(rows):
        raw=x['text']
        if x['t']>.60*duration and re.search(QUIZ,raw):break
        s=clean(raw,title)
        if x['t']<min(duration*.15,65) and re.search('上节课|上次课|上一节|上一课',raw):
            for y in rows[i:i+3]:
                if re.search('这节课|本节|今天我们|这一课',y['text']):break
                hist.append(y)
            continue
        if not s or any(y is x for y in hist):continue
        present.update(grams(s,4))
        reference.append((x,s))
    refs={};lists=[];defaults=[]
    for x,s in reference:
        if '重复' in s:
            for term,retain in duplicates(s):refs.setdefault(term,[]).append((retain,x))
        if '默认' in s:defaults.append((x,s))
        lists.extend((x,n,name) for n,name in enumeration(s))
    for c in result['claims']:
        sent=c['text'];notes=c['notes'];c['backing']=[]
        def add(msg,row):
            if msg not in notes:notes.append(msg)
            if not c['backing'] or c['backing'][-1]['t']!=row['t']:c['backing'].append(dict(t=row['t'],s=row['text']))
        if versions(sent)<=all_seen:
            notes[:]=[v for v in notes if not v.startswith('材料没有直接给出数值')]
        for term,retain in duplicates(sent):
            evidence_rows=refs.get(term,[])
            if evidence_rows and all(r!=retain for r,_ in evidence_rows):
                add('关于 '+term+' 的保留或去除关系与原讲解相反',evidence_rows[0][1])
        if '默认' in sent:
            # Match the named action, then require a stated positive/negative form nearby.
            for word in re.findall('(?:不|并非|不会|默认是|默认的都是)([一-龥]{3,8})',sent):
                word=word[:4]
                for x,z in defaults:
                    if len(word)>=3 and re.search('默认.{0,7}?(?:是|为|都)'+word,z) and not re.search('不.{0,1}'+word,z) and re.search('不(?:会)?'+word,sent):
                        add('默认行为的肯定或否定与原讲解不同',x);break
        for x,n,name in lists:
            shared=next((name[:l] for l in range(min(len(name),7),2,-1) if name[:l] in sent),None)
            if not shared:continue
            tail=sent.split(shared,1)[-1]
            if not re.search('分别|依次|包括|分为|是|为',tail):continue
            seq=re.split('、|以及|和|与',tail.strip('。'))
            if 1<len(seq)<n and '等' not in tail:
                add('原讲解给出 '+str(n)+' 项，当前列举可能不完整',x);break
        for x in hist:
            unique=(grams(x['text'],4)-present)&grams(sent,4)
            if len(unique)>=2:
                add('包含主要出现在上节回顾中的表述',x);break
    kept=[c['text'] for c in result['claims'] if not c['notes']]
    result['text']=''.join(kept)
    result['flags']=[s for s in result['flags'] if not s.startswith(('有句子','未形成'))]
    if len(kept)!=len(result['claims']):result['flags'].append('有句子被移至待核对区，请对照原讲解。')
    if not kept:result['flags'].append('本讲没有通过规则检查的总结草稿。')
    return result
