"""Offline study guide, linked to the original chapter and frame. No generated facts."""
import re,bisect,html,base64,collections,math
from pathlib import Path
import digest
from speech import stamp
from fusion import TITLE,VERSION

def compact(s):
    s=digest.compact(s)
    return re.sub(r'^(?:(?:好|好的|那么|各位同学|同学们|大家好|我们再来看一下|这里需要注意的是|我们可以看到)[，,：\s]+)+','',s).strip(' ，,')

QUIZ=re.compile(r'正确的是|错误的是|下面哪|下列哪|选项|选[ABCD]|第.{1,3}题|[ABCD][、.．]|[A-D]允许|答案是')
CHATTER=re.compile(r'这里同学|同学们|这节课呢|欢迎|来看一下|大家好|下课|再见|谢谢|听得见|有问题吗|我们接下来|下一课|下一节课|明白吗|重中之重|高频的内容|阅读题最爱考')
def concepts(docs):
    """Mine recurrent spans bounded by varied contexts, with a bias toward topic nouns."""
    hits=collections.Counter()
    contexts={}
    when={}
    prefix=re.compile('^(?:只在|只有|还有|出现|每个|一个|写到|在于|定义函数|我们|这里|就是|然后|那么|什么|这个|一个|它的|现在|大家|可以|不能|没有|通过|比如|所以|的话|进行|如果|因为|或者|这样|也就|当中|一下|来|的|是|不|这|那|把|有|要|得|用|在|给|以|而|你|我|他|它|能|个|对|去|和|为|说|叫|就|都|让|第|如|再|到|了)')
    for x in docs[:4000]:
        text=x['text'][:240]
        if QUIZ.search(text) or '下一课' in text:continue
        for m in re.finditer(r'[a-zA-Z_][a-zA-Z_0-9]{2,28}|[\u4e00-\u9fff]{2,}',text):
            group=m.group()
            latin=group.isascii()
            for i in range(1 if latin else len(group)-1):
                for n in ([len(group)] if latin else range(2,min(7,len(group)-i+1))):
                    term=group[i:i+n]
                    if not latin and (prefix.match(term) or re.search('[的呢嘛吗啊我你它这那而了]|[时在是个和有要到把让给做上用来为去与中下都说跟能当]$',term)):continue
                    if term in ('每秒','每次','个数','表当','运行','分别','说明','我们','唯一','只要','返回','多个','两个','数据','过程','同学','时候','表示','比如','需要','注意','出现','首先','方式','情况','问题','地方','看一下','开始','通过','意思','完成','需要注意','接下来','相关','什么','允许','等于','直接','这样','自己','为什么','分别','接着'):continue
                    if term not in hits and len(hits)>36000:continue
                    hits[term]+=1
                    when.setdefault(term,x['t'])
                    if term not in contexts:contexts[term]=(set(),set())
                    left,right=contexts[term]
                    if len(left)<6:left.add(text[m.start()+i-1] if m.start()+i else '^')
                    if len(right)<6:right.add(text[m.start()+i+n:m.start()+i+n+1] or '$')
    ranks=[]
    for term,count in hits.items():
        if count<2:continue
        left,right=contexts[term]
        compound=len(term)>=4 and re.search(r'(约束|变量|函数|参数|方法|定理|语句|音量|算法|向量|矩阵|模型|类型|数据|结构|运算|模式|规则|表达式)$',term)
        if compound and re.search('在|看|使用|多少|然后|第|只|之前|遇到|到|通过',term):continue
        if not term.isascii() and min(len(left),len(right))<2 and not compound:continue
        noun=re.search('约束|变量|参数|函数|方法|模型|算法|原理|定理|效率|类型|系统|数值|数据|向量|矩阵|信号|结构|指令|对象|返回值|指数|系数|时间|波形|频率|周期|率|振幅',term)
        score=math.log1p(count)*(1.55 if noun else 1)*(1.2 if term.isascii() else min(1.6,len(term)**.35))
        if len(term)>2 and not term.isascii():score*=min(1,min(len(left),len(right))/3)
        if compound and len(term) in (4,5) and not re.search('当|着|和|种|看|然后|说|多少|么|可以|比如|叫做|包括|使用|通过|称为|那个|这个|对于|如果|允许',term):score+=4.5
        if len(term)==2 and term in ('约束','变量','参数','函数','定理','类型','算法','模型','结构') and len(docs)>30:score*=.47
        ranks.append((score,term))
    out=[]
    for score,t in sorted(ranks,reverse=True):
        if any(t in u or u in t for u in out):continue
        out.append(t)
        if len(out)==5:break
    return [dict(text=t,t=when[t]) for t in sorted(out,key=when.get)]

def label(s):
    if QUIZ.search(s):return '练习'
    for tag,pattern in [('注意','注意|避免|严禁|不能|不得|容易|错误|必须|例外'),
                        ('例子','举例|比如|举个|例如|假设|示例'),
                        ('练习','作业|练习|请大家|课后|思考题'),
                        ('步骤','首先|然后|接着|最后|第一步|第二步|点击|选择|输入|执行|打开|创建'),
                        ('对比','不同|相比|区别|相同|相反|而不是'),
                        ('定义','称为|表示|定义|指的是|是指|就是|是每|叫作|用来|是一个|用于|是.{2,16}的')]:
        if re.search(pattern,s):return tag
    return '要点'

def points(section,rows,topics):
    candidates=[]
    seeds=section.get('points',[])
    selected={x['t'] for x in seeds}
    for x in rows or seeds:
        text=compact(x['text'])
        if not text or len(text)<4:continue
        tag=label(text)
        score=1.1*(x['t'] in selected)+1.5*(tag!='要点')+min(1,len(text)/18)
        score+=min(3,sum(1.45 for key in topics if key['text'] in text))
        if re.search('^(?:所以|但是|它|他|这个|那么|然后|这样|声明这里|等于|比如说在|如果你|接着|也就是说)',text):score-=1.7
        if re.search('首先|称为|是指|特点|决定|用于|含义|是一种|定义|分别是|越.+越',text):score+=1
        if CHATTER.search(text) or QUIZ.search(text):score-=6
        if re.search('格式是$|分为$|包括$|怎么定义|例如$|先学|这一节|接下来|表当|你一个|第.行|有多少|是不是|那么这个|^这里|的话',text):score-=3
        if re.search('欢迎|大家好|下课|再见|谢谢|听得见|有问题吗|我们接下来|明白吗|这节课呢',text):score-=4
        if text.endswith(('吗','？','?')):score-=1
        if digest.OPEN_END.search(text):score-=3
        candidates.append((score,x['t'],text,tag,x['source']))
    chosen=[]
    for score,t,text,tag,src in sorted(candidates,key=lambda r:-r[0]):
        if score<0 and (chosen or CHATTER.search(text) or QUIZ.search(text)):continue
        key=set(digest.tokens(text))
        if any(text==x['text'] or (len(key)>3 and len(key&other)/max(1,len(key|other))>.62) for x,other in chosen):continue
        if sum(x['tag']==tag for x,_ in chosen)>=2:continue
        chosen.append((dict(t=t,text=text,tag=tag,source=src),key))
        if len(chosen)>=4:break
    return [x for x,_ in sorted(chosen,key=lambda pair:pair[0]['t'])]

def build(d,cues,items):
    lesson=d['mode']=='lesson'
    rows=d['rows']
    pics=[x for x in rows if not x.get('manual')]
    times=[x['start'] for x in pics]
    docs=[dict(t=c['start'],text=c['text'],source='字幕') for c in cues]
    if not docs:docs=[dict(t=r['start'],text=digest.compact(r['text']),source='课件') for r in pics if r['text'].strip()]
    starts=[x['t'] for x in docs]
    topics=concepts(docs) if lesson else []
    sections=[]
    seen=set()
    for ch in d['chapters']:
        a,b=ch['t'],ch['end']
        chunk=docs[bisect.bisect_left(starts,a):bisect.bisect_left(starts,b)]
        notes=points(ch,chunk,topics) if lesson else [dict(t=x['t'],tag=x['kind'],text=x['text'],source=x['source'],
            owner=x['owner'],due=x['due'],done=x['done']) for x in items if a<=x['t']<b]
        if not notes and chunk:notes=points(ch,chunk,topics)
        section=dict(t=a,end=b,title=ch['title'],notes=notes)
        for n in notes:
            i=bisect.bisect_right(times,n['t'])-1
            if i<0 or n['t']>=pics[i]['end']:continue
            r=pics[i]
            n['frame']=r['file']
            if 'image' not in section and r['file'] not in seen:
                section.update(image=r['file'],frameTime=r['t'])
                seen.add(r['file'])
        sections.append(section)
    pool=[n for ch in sections for n in ch['notes']]
    if lesson:
        # Cover different parts of a lecture. Give examples lower priority than definitions.
        usable=[n for n in pool if not CHATTER.search(n['text']) and not QUIZ.search(n['text']) and n['tag']!='练习']
        ranked=[]
        for n in usable or pool:
            t=n['text']
            score=sum(2 for term in topics if term['text'] in t)+int(n['tag'] in ('定义','注意','对比'))
            score+=int(bool(re.search('首先|称为|是指|特点|决定|用于|含义|是一种|定义|分别是|越.+越',t)))
            score-=4*int(bool(re.search('格式是$|怎么定义|先学|只是定义|的一个特点|^分别是|表当|你一个|第.行|有多少|是不是|那么这个|^这里|的话|对吧|是什么|OK好',t)))
            score-=2*int(bool(re.match('所以|但是|然后|那个|这个|它|如果你|默认值|声明这里|比如|接着',t)))
            ranked.append((score,n))
        candidates=[]
        for score,n in sorted(ranked,key=lambda x:-x[0]):
            if any(abs(n['t']-x['t'])<min(28,d['duration']*.06) for x in candidates):continue
            candidates.append(n)
            if len(candidates)==(3 if topics else 4):break
        candidates.sort(key=lambda n:n['t'])
    else:
        candidates=sorted(pool,key=lambda n:({'决策':0,'待办':1,'待确认':2}.get(n['tag'],3),n['t']))
    summary=[]
    for n in candidates:
        if n['text'] not in {x['text'] for x in summary}:summary.append(n)
        if len(summary)>=4:break
    counts={tag:sum(x['tag']==tag for x in pool) for tag in dict.fromkeys(n['tag'] for n in pool)}
    if lesson:
        intro=('本节反复提到'+'、'.join(x['text'] for x in topics)+'。') if topics else ''
    else:
        intro=' · '.join(str(counts[x])+' 项'+x for x in ('决策','待办','待确认') if counts.get(x))
    return dict(sections=sections,summary=summary,counts=counts,total=len(pool),intro=intro,topics=topics)

def illustration(folder,d,out):
    """Portable self-contained HTML. Stream assets instead of holding a long document in RAM."""
    esc=html.escape
    def clock(t):return stamp(t).split('.')[0]
    def item(n):
        extra=''
        if n['tag']=='待办':
            extra=' · '.join(filter(None,[n.get('owner'),n.get('due'),'已完成' if n.get('done') else '待完成']))
        return ('<p><b>'+clock(n['t'])+'　'+esc(n['tag'])+'</b>　'+esc(n['text'])+
                ('<br><small>'+esc(extra)+'</small>' if extra else '')+'</p>')
    guide=d['guide']
    images={r['file']:r for r in d['rows'] if r.get('keep')}
    seen=set()
    with out.open('w',encoding='utf8') as f:
        put=f.write
        put('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(d['name'])+'</title>')
        put('<style>body{font:16px/1.8 "Microsoft YaHei",sans-serif;color:#173136;margin:auto;padding:5%;max-width:860px;overflow-wrap:anywhere}small,b,a{color:#087566}h2{border-top:1px solid #c5dbd6;padding-top:20px}img{max-width:100%;border-radius:12px}blockquote{margin:0;background:#edf8f5;padding:12px 20px;white-space:pre-wrap}figure{margin:14px 0;break-inside:avoid}nav a{margin-right:14px}p{white-space:pre-wrap}</style>')
        put('<small>'+esc(TITLE)+'</small><br><small>FrameNote '+esc(VERSION)+'</small><h1>'+esc(d['name'])+'</h1><h2>内容概览</h2>')
        def render_draft(entry,label):
            if entry.get('stale') and not entry.get('edited'):return
            put('<blockquote><b>'+esc(label)+(' · 已校订' if entry.get('edited') else ' · 草稿')+'</b><p>'+esc(entry['text'])+'</p><small>'+esc((entry['model']+' · ' if entry.get('provider') else '')+entry['source'])+' · 请核对原文　'+esc(' · '.join(entry['warnings']))+'</small></blockquote>')
            if entry.get('stale'):return
            if entry.get('stage'):
                st=entry['stage']
                put('<h3>章节要点</h3><small>对应生成稿，语义与条件比对仅供回查。</small>')
                for sec in st['sections']:
                    put('<b>第 '+str(sec['number'])+' 章</b>')
                    if sec['reason']:put('<p>'+esc(sec['reason'])+'</p>')
                    for z in sec['points']:
                        label={'match':'有相近表述','partial':'可能未写全','weak':'未找到相近表述'}[z['status']]
                        put('<p><small>'+clock(z['t'])+' · '+esc(z.get('role','讲解'))+' · '+label+'</small> '+esc(z['s'])+'</p>')
                return
            for block in entry.get('blocks',[]):
                put('<h3>'+esc(block['title'])+'</h3>')
                for x in block['entries']:
                    fields=[x['src'],x.get('owner',''),x.get('due','')]
                    if 'done' in x:fields.append('已完成' if x['done'] else '待完成')
                    put('<p><small>'+clock(x['t'])+'　'+esc(' · '.join(filter(None,fields)))+'</small>　'+esc(x['text'])+'</p>')
            if len(entry['parts'])>1:
                for part in entry['parts']:put('<p><small>'+clock(part['start'])+' – '+clock(part['end'])+'</small>　'+esc(part['text'])+'</p>')
        def draft(i):
            entry=d.get('writer',{}).get('saved',{}).get(str(i))
            if entry:render_draft(entry,'离线总结' if i==-1 else '本章总结')
        draft(-1)
        for r in d.get('writer',{}).get('ranges',[]):render_draft(r,'片段总结　'+clock(r['start'])+' – '+clock(r['end']))
        put('<p>'+esc(guide['intro'])+'</p>')
        for n in guide['summary']:put(item(n))
        put('<nav>'+''.join('<a href="#p'+str(i)+'">'+esc(x['title'])+'</a>' for i,x in enumerate(guide['sections']))+'</nav>')
        def figure(r):
            name=r['file']
            if name in seen or not re.fullmatch('[0-9a-f]+[.]jpg',name):return
            seen.add(name)
            path=folder/name
            if path.is_file():
                put('<figure><img alt="画面" src="data:image/jpeg;base64,'+base64.b64encode(path.read_bytes()).decode()+'"><figcaption>'+clock(r['t'])+'</figcaption></figure>')
            if r['note']:put('<blockquote>'+esc(r['note'])+'</blockquote>')
        for i,ch in enumerate(guide['sections']):
            put('<h2 id="p'+str(i)+'">'+esc(ch['title'])+'　<small>'+clock(ch['t'])+'</small></h2>')
            draft(i)
            for n in ch['notes']:
                if n.get('frame') in images:figure(images[n['frame']])
                put(item(n))
            for r in images.values():
                if ch['t']<=r['t']<ch['end'] and (r.get('manual') or r['note'] or r.get('star')):figure(r)
        for r in images.values():
            if r['note'] or r.get('manual'):figure(r)
        put('</html>')
