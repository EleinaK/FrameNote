"""Offline evidence preparation and conservative reduction of generated notes."""
import re, bisect, difflib
import digest

def norm(s):
    return ''.join(re.findall(r'[a-z0-9\u4e00-\u9fff]',s.lower()))

def words(s):
    return set(digest.tokens(s))

def overlap(a,b):
    return len(a&b)/max(1,min(len(a),len(b)))

def signature(s):
    return re.findall(r'\d+(?:\.\d+)?|不|未|否|无|禁止|没|仅|必须|至少|最多|[<>≤≥]',s)

def screen_text(s,near):
    text=digest.compact(re.sub(r'\b\d{1,3}\s*/\s*\d{1,3}\b','',s))
    text=re.sub(r'\s+',' ',text).strip()
    text=re.sub(r'^[A-Z ]{2,10}\s*[|/｜]\s*[A-Z ]{2,15}\s*','',text)
    # A dense page of OCR often contains unrelated columns, headers and damaged characters.
    # For those pages only carry short formulas / terms, never the entire page into every chapter.
    if near and len(norm(text))>104:
        terms=re.findall(r'[(（]([A-Za-z][A-Za-z0-9 _./+-]{2,28})[)）]',text)
        terms+=re.findall(r'\b[A-Za-z]{1,12}\s*=\s*[A-Za-z0-9+*/().\-^]{1,24}',text)
        terms+=[x.strip() for x in re.split('[。；]',text) if 5<=len(x)<=34 and len(words(x)&words(near))>=2]
        return '、'.join(dict.fromkeys(x for x in terms if norm(x) not in norm(near)))[:80]
    chosen=[]
    for line in re.split(r'[。；\n]|[|｜]',text):
        line=line.strip(' •·—-')
        k=norm(line)
        if len(k)<4 or k in norm(near) or not re.search('[A-Za-z\u4e00-\u9fff]',line):continue
        if re.search(r'https?://|版权所有|扫码关注|点击订阅|激活Windows',line,re.I):continue
        if any(norm(z)==k for z in chosen):continue
        if len(k)>12 and overlap(words(line),words(near))>.91 and len(words(line))<=len(words(near)) and not signature(line):continue
        chosen.append(line)
    return '。'.join(chosen)[:165]

def material(d,cues):
    rows=[(c['start'],c['end'],c['text'].strip(),'字幕') for c in cues if c['text'].strip()]
    times=[x[0] for x in rows]
    slides=[]
    for r in d.get('rows',[]):
        if r.get('manual') or r.get('dup') is not None or not r.get('text','').strip():continue
        a,b=r['start'],r['end']
        idx=max(0,bisect.bisect_right(times,a)-1)
        near=''.join(x[2] for x in rows[idx:min(idx+15,bisect.bisect_left(times,b))] if x[1]>a)
        text=screen_text(r['text'],near)
        if not text:continue
        if slides and slides[-1][1]>=a-.5 and norm(slides[-1][2])==norm(text):
            slides[-1]=(slides[-1][0],b,text,'课件')
        else:slides.append((a,b,text,'课件'))
    return sorted(rows+slides,key=lambda r:r[0])

def source(rows):
    types={r[3] for r in rows}
    return '字幕 + 课件' if len(types)>1 else '画面文字' if '课件' in types else '字幕'

def select(rows,a,b,clip=True):
    return [(max(t,a),min(end,b),s,k) for t,end,s,k in rows
            if t<b and end>a and (clip or t>=a)]

def groups(rows,limit=560):
    """Prefer pauses, complete sentences and changes of topic over hard length cuts."""
    buf=[];length=0
    for t,end,text,kind in rows:
        rest=text
        while rest:
            n=min(len(rest),limit-8)
            if n<len(rest):
                cut=max(rest.rfind(c,n//2,n) for c in '。！？；，, ')
                if cut>0:n=cut+1
            piece=rest[:n];rest=rest[n:]
            s=('【课件】' if kind=='课件' else '')+piece
            if buf and length+len(s)+1>limit:
                options=[];used=0
                for i,(a,b,m,_) in enumerate(buf,1):
                    used+=len(m)+1
                    if used<limit*.53:continue
                    nxt=buf[i] if i<len(buf) else (t,end,s,kind)
                    score=digest.transition(m,nxt[2],nxt[0]-b,nxt[3]=='课件')+used/limit
                    options.append((score,i))
                j=max(options)[1] if options else len(buf)
                if sum(len(x[2])+1 for x in buf[j:])+len(s)+1>limit:j=len(buf)
                yield buf[:j]
                buf=buf[j:];length=sum(len(x[2])+1 for x in buf)
            buf.append((t,end,s,kind));length+=len(s)+1
    if buf:yield buf

QUESTION=re.compile(r'(?:第.{1,4}题|下列|如下|以下).{0,65}(?:正确|错误|不属于|选项|选择)|(?:单项|多项)选择题')
OPTION=re.compile(r'^(?:选项)?[A-DＡ-Ｄ](?=[.．、） ：:，\u4e00-\u9fff])')
ANSWER=re.compile(r'答案|标准选|正确的[是呢]|之前说过|因为|解析|回顾|我们知道|所以|最后总结|正确做法|注意的是|我们来分析')

def prepare(chunk,mode):
    parts=[];quiz=False
    for _,_,text,kind in chunk:
        if mode=='lesson':
            if QUESTION.search(text):
                quiz=True
                explanation=re.search(r'(?:解析|正确做法|原因是|因为)[：:， ]?.{7,}',text)
                if not explanation:continue
                text=explanation[0];quiz=False
            if OPTION.match(text) and not re.match('[A-D]语言|[A-D]类',text):
                quiz=True;continue
            if quiz:
                if ANSWER.search(text) or len(text)>=40 or digest.TRANS.match(text):quiz=False
                else:continue
            if re.search(r'答案|这道题|第[一二三四\d]+题|^[很那]?显然是[A-D]|^是不是[A-D]|应该是[A-D]|这节课就到',text) and len(text)<43:continue
            text=re.sub(r'^(?:好[，,]?同学们[，,]?|明白了吧[，,]?|同学们[，,])','',text)
        if text.strip():parts.append(text)
    return '\n'.join(parts).strip()

def overview(notes,mode,limit):
    if len(notes)<2:return notes[0]['text'] if notes else ''
    if mode=='meeting':return compact('\n'.join(n['text'] for n in notes),mode,limit)
    # Give separate sections a chance to contribute before admitting another sentence.
    chosen=[];known=set();used=0
    pool=[]
    for index,n in enumerate(notes):
        if any(QUESTION.search(e['text']) for e in n['evidence']) and len(notes)>3:continue
        options=[]
        for s in re.split(r'(?<=[。！？!?])\s*|\n+',n['text']):
            s=s.strip()
            if len(norm(s))<6 or re.search(r'这节课|同学们|举例|比如|举个例子|我的|这条|这个|这种|^所以|^因为|^如果|^主要作用|^它|^其作用|[？?]',s):continue
            w=words(s)
            options.append((s,w))
        if options:pool.append((index,options))
    budget=max(90,min(260,int(limit*.35)))
    for index,options in pool:
        candidates=[]
        for i,(s,w) in enumerate(options):
            if used+len(s)>budget:continue
            novelty=len(w-known)/max(1,len(w))
            if novelty<.49:continue
            score=novelty+.22*bool(re.search('是指|保证|用于|允许|必须|是对|通过|确保|定义|只有|条件',s))-.1*(len(s)>62)-.06*i
            candidates.append((score,-i))
        if candidates:
            s,w=options[-max(candidates)[1]]
            chosen.append(s);known.update(w);used+=len(s)
    return ''.join(chosen) or compact('\n'.join(n['text'] for n in notes),mode,limit)

def compact(text,mode,chars):
    """Choose whole generated sentences, rewarding new information and preserving qualifiers."""
    if mode=='meeting':budget=max(100,min(440,int(chars*.65)))
    else:budget=max(62,min(300,round(chars*.40)))
    lines=[];seen=set()
    for line in re.split(r'(?<=[。！？!?])\s*|\n+',text.strip()):
        line=line.strip(' \t#*')
        k=norm(line)
        if not k or k in seen:continue
        seen.add(k)
        w=words(line)
        if any(signature(line)==signature(s) and
               (difflib.SequenceMatcher(None,k,norm(s)).ratio()>.88 or
                len(w)>5 and len(w&v)/max(len(w),len(v))>.83) for s,v in lines[-14:]):continue
        lines.append((line,w))
    if not lines:return ''
    keep=[];used=0;known=set()
    while lines and len(keep)<16:
        candidates=[]
        for i,(s,w) in enumerate(lines):
            if not s or (keep and used+len(s)>budget):continue
            score=len(w-known)/max(1,len(w))+.22/(i+1)
            if re.search(r'必须|只有|原因|因为|不能|才会|注意|未定|待定|负责|决定|尚未|不允许|不得|否则|当且仅当',s):score+=.32
            if re.search(r'举例|例如|比如|第.题|看看|你们|[？?]|我的|这条|这种|这个|^所以|^因为|^如果|这里|这时候|同学们',s):score-=.65
            if mode=='lesson' and len(lines)>4 and re.search(r'^[我你他]|^[所以因为]{2}|[，,]你|这(?:条|样|种)',s):continue
            if mode=='lesson' and len(lines)>5 and len(s)>68:score-=.4
            if mode=='lesson' and len(lines)>5 and len(s)<11:score-=.3
            if len(s)>budget:score-=.55
            if len(w)>=4 and len(w-known)<2 and not signature(s):continue
            if keep and score<.48:continue
            candidates.append((score,-i))
        if not candidates:break
        i=-max(candidates)[1]
        s,w=lines[i];keep.append((i,s));known.update(w);used+=len(s)
        lines[i]=('',set())
    return ''.join(s for _,s in sorted(keep)) or text.strip()

def checks(source,text):
    risks=[]
    if re.search(r'(?:不会|不允许|不可以|不得|不支持|没有|禁止|不能|不超过|尚未)',source) and not re.search('不|禁止|无|未|没|待定',text):
        risks.append('可能遗漏否定条件')
    if re.search('仅当|连续|除非|只有|至少|最多|大于|小于|超过',source) and not re.search('仅当|连续|除非|只有|至少|最多|大于|小于|超过|[<>≤≥]',text):
        risks.append('请核对限制条件')
    for term in re.findall(r'不(?:允许|支持|可以|能)[\u4e00-\u9fff]{2,5}',source):
        if term[1:] in text and term not in text:risks.append('可能存在否定含义变化');break
    if re.search('唯一.{0,10}允许(?:同|重复|相同)值',text):risks.append('可能有相互矛盾的表述')
    return risks

def blocks(d,rows,items):
    """These rows come directly from the evidence, independent of the model's paraphrase."""
    if d['mode']=='meeting':
        groups=[]
        for kind,label in [('决策','会议决定'),('待办','行动清单'),('待确认','待确认事项')]:
            entries=[dict(t=x['t'],text=x['text'],src=x['source'],owner=x['owner'],due=x['due'],
                          done=x['done'],checked=x['checked']) for x in items if x['kind']==kind]
            if entries:groups.append(dict(title=label,entries=entries))
        return groups
    buckets={'核心知识':[],'条件与易错点':[],'实例与操作':[],'课件补充':[]}
    for t,end,s,k in rows:
        if k=='课件':label='课件补充'
        elif re.search('课后|练习|观察|尝试|实验步骤',s):label='实例与操作'
        elif re.search(r'注意|只有|条件|必须|不能|不得|不要|不允许|区别|易错|否则|至少|前提|禁止|错误',s):label='条件与易错点'
        elif re.search('例如|比如|举例|首先|然后|打开|执行|运行|输入|点击|步骤',s):label='实例与操作'
        else:label='核心知识'
        if QUESTION.search(s) or OPTION.match(s) or re.search(r'答案|第.题|[?？]$|[A-D][允许不]',s):continue
        bucket=buckets[label]
        if len(norm(s))<4 or len(bucket)>=80:continue
        bucket.append(dict(t=t,text=s,src=k))
    groups=[]
    for label,bucket in buckets.items():
        selected=[]
        for e in sorted(bucket,key=lambda e:(not bool(re.search('是指|表示|称为|定义|就是|决定|必须|原因|不允许',e['text'])),abs(36-len(e['text'])))):
            if all(overlap(words(e['text']),words(x['text']))<.78 for x in selected):selected.append(e)
            if len(selected)>=3:break
        if selected:groups.append(dict(title=label,entries=sorted(selected,key=lambda x:x['t'])))
    return groups

