"""Check every sentence against local transcript windows. No stored answers or course IDs."""
from context15 import *

def support(sentence,windows):
    q=grams(sentence);kw=words(sentence)
    def match(w):
        a=w[1]
        return len(q&a)/(max(len(q),1)**.65*max(len(a),1)**.35)+.12*len(kw&w[2])/max(1,len(kw))
    best=max(windows,key=match)
    return best[0],round(match(best),3)

def verify(text,ended,title,facts,rows,duration):
    review=extra_review(check(text,facts,ended,title),title,facts,rows,duration)
    windows=[];versions_seen=set()
    for i,x in enumerate(rows):
        if x['t']>.60*duration and re.search(QUIZ,x['text']):break
        for part in [rows[i:i+1],rows[i:i+2]]:
            if not part or part[-1]['t']-x['t']>22:continue
            raw=''.join(a['text'] for a in part)
            s=clean(raw,title)
            if not s:continue
            versions_seen.update(versions(s))
            windows.append((dict(t=x['t'],s=raw),grams(s),words(s)))
    if not windows:raise ValueError('没有可核对的讲解')
    kept=[];substituted=set()
    for c in review['claims']:
        line=c['text'];notes=c['notes']
        ref,score=support(line,windows)
        c['nearest']=ref;c['score']=score
        if score<.115:notes.append('与整讲内容的对应关系较弱')
        if re.search('只能|一律|永远|(?<!非)(?<!是)(?<!不)所有.{0,6}都',line) and not re.search('必须|只|一定|都|全|要|才',ref['s']):
            notes.append('原讲解未明确支持这个强制条件')
        if re.search(r'\d{13,}',line):notes.append('长数字可能由多段听写连写，请核对')
        if re.match(r'^(课题|从同一讲按时间提取的事实候选)[：:]',line):
            notes.append('疑似重复输入标题或指令')
        # Passive negation, e.g. "PACK 不进行重复项的移除".
        for m in re.finditer(r'(?<![a-z])([a-z]+(?:\s+all)?)(?![a-z])[^a-z。；]{0,22}?不(?:会|做|执行|进行)?重复[^，。；]{0,6}?(剔除|去除|移除|删除)',line,re.I):
            term=m[1].upper()
            found=[(value,z) for z,_,_ in windows if '重复' in z['s'] for word,value in duplicates(clean(z['s'],title)) if word==term]
            if found and all(not value for value,_ in found):
                notes.append('关于 '+term+' 的保留或去除关系与原讲解相反')
                c['backing'].append(min((z for _,z in found),key=lambda z:len(z['s'])))
        if versions(line)-versions_seen-versions(title):notes.append('讲解中未找到相同数值')
        # Direct quote only when the earlier check located a concrete contradiction.
        direct=any(('关系与原讲解相反' in m or '默认行为的肯定' in m) for m in notes)
        fixes=[]
        if direct:
            for r in c['backing']:
                if 6<len(r['s'])<=130 and r['t'] not in substituted and not re.search('？|[?]|对不对|是不是',r['s']):
                    fixes.append(r);substituted.add(r['t'])
        c['replacement']=fixes
        if not notes:kept.append(line)
        for r in fixes:kept.append('【讲稿原文】'+r['s'])
    review['text']=''.join(kept)
    review['flags']=[]
    if any(c['notes'] for c in review['claims']):review['flags'].append('部分句子已移至待核对区，直接纠正采用讲稿原文。')
    if not kept:review['flags'].append('没有可直接显示的总结，请查看逐句依据。')
    return review
