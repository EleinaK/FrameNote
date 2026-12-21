"""Evidence-linked local summaries. No model or API needed for this module."""
import math,re,collections,bisect,difflib

def compare(voice,screen):
    """Suggest only long near-identical Chinese text spans. Don't overwrite speech."""
    clean=lambda t:''.join(re.findall(r'[\u4e00-\u9fff]',t))
    a,b=clean(voice),clean(screen)[:700]
    if not 9<=len(a)<=90 or len(b)<len(a) or a in b:return ''
    m=difflib.SequenceMatcher(None,a,b,autojunk=False).find_longest_match()
    start=m.b-m.a
    if m.size<6 or start<0:return ''
    alt=b[start:start+len(a)]
    if len(alt)==len(a) and 0<sum(x!=y for x,y in zip(a,alt))<=min(2,len(a)//9):
        return alt
    return ''
from speech import stamp
from fusion import VERSION as DISPLAY_VERSION

def compact(t):
    return re.sub(r'(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])','',t).strip()

def tokens(t):
    for s in re.findall(r'[a-z0-9]{2,}|[\u4e00-\u9fff]+',t.lower()):
        if s.isascii():yield s
        else:
            for i in range(len(s)-1):
                if s[i:i+2] not in ('我们','一个','这个','今天','然后','进行','就是','可以','大家','现在'):
                    yield s[i:i+2]

def rank(docs,n,audit=None):
    # Sparse TF-IDF and a redundancy penalty. Each score is tied to one source.
    if len(docs)<=n:
        if audit is not None:
            audit.extend(dict(t=x['t'],size=len(docs),score=None) for x in docs)
        return docs
    tf=[collections.Counter(tokens(r['text'])) for r in docs]
    df=collections.Counter(k for row in tf for k in row)
    def norm(row):
        length=math.sqrt(sum(x*x for x in row.values())) or 1
        return {k:v/length for k,v in row.items()}
    rows=[norm({k:(1+math.log(v))*(1+math.log((len(tf)+1)/(1+df[k]))) for k,v in t.items()}) for t in tf]
    center=collections.Counter()
    for row in rows:center.update(row)
    center=norm(center)
    def dot(a,b):return sum(v*b.get(k,0) for k,v in a.items())
    vals=[dot(row,center)+.07*min(len(doc['text'])/24,1)+.04*bool(re.search('重点|决定|负责|原理|总结|结论|注意|要求|需要|must|important',doc['text'],re.I)) for row,doc in zip(rows,docs)]
    base=vals[:]
    chosen=[]
    for _ in range(n):
        i=max(range(len(vals)),key=vals.__getitem__)
        if vals[i]<-.1:break
        if audit is not None:
            audit.append(dict(t=docs[i]['t'],size=len(docs),score=round(vals[i],5),base=round(base[i],5),center=round(dot(rows[i],center),5),terms=sorted(rows[i],key=rows[i].get,reverse=True)[:6]))
        chosen.append(i)
        vals[i]=-9
        for j,row in enumerate(rows): vals[j]-=.32*dot(row,rows[i])
    return [docs[i] for i in sorted(chosen)]

def classify(t):
    # Candidate labels only. Keep the whole original sentence for human review.
    if re.search(r'未定|未明确|待定|尚未|没有确定|还没|待确认|是否|[?？]|pending|unclear|not decided',t,re.I):return '待确认'
    if re.search(r'未决定|不需要|未通过|未同意|无法确定|没有通过|不同意|不再|并未|没有决定|不负责|取消|建议|考虑|可能|如果|假如|不确定|暂不|尚需|不决定|不采用|not going',t,re.I):return '讨论'
    if re.search(r'负责|请.{1,12}(提交|完成|跟进|整理)|需要.{1,25}(更新|完成)|截止|分配给|assigned to|action item|will submit',t,re.I):return '待办'
    if re.search(r'决定|确定采用|达成一致|同意采用|通过了|agreed to|decided',t,re.I):return '决策'
    return '讨论'

# Keep cue times and source indices intact. Never rewrite the transcript in storage.
NOISE=r'(?:[嗯呃额唔啊噢哦诶哎]+|那个那个|这个这个|就是说|怎么说呢|怎么讲呢|那个|这个|然后呢|对吧|是吧)'
SEP=r'[，,、。.!！?？；;：:\s]+'
TRANS=re.compile(r'^(?:(?:好[的了]?|那么|然后)[，,\s]*)?(?:接下来|下面我们|下一[个项章节]|第[一二三四五六七八九十\d]+[章节部分]|再来看看|换个话题|回到正题|最后我们)')
INTRO=re.compile(r'^(?:(?:好[的了]?|那么|然后|接下来|下面|今天|现在|首先|最后|本节课|这一节|我们|大家|一起来|一起|再来|再|来|先|主要|重点|继续|开始|将要|要|简单|具体|谈谈|讲讲|说说|看看|学习|讨论|介绍|讲解|了解|分析|讲一下|看一下|讲的是|说的是|关于|一下|的是|第[一二三四五六七八九十\d]+[章节部分]+)[，,：:\s]*)+')

def polish(text):
    s=text.strip()
    # Bound ambiguous words by punctuation. Keep 这个问题、额度、然后提交等.
    s=re.sub(r'(^|[，,。！？；：、\s])(?:'+NOISE+SEP+r')+',r'\1',s)
    s=re.sub(r'^(?:[嗯呃唔]+|啊+(?=我们|这个|接下来|那么|然后))[，,\s]*','',s)
    s=re.sub(r'(?<=[\u4e00-\u9fff])(?:啊|呃|嗯|唔)+(?=[，。！？；]|$)','',s)
    s=re.sub(r'^(?:那个|这个|然后|就是)(?:[，,\s]*(?:那个|这个|然后|就是))+(?=我们|大家|今天|接下来|首先)','',s)
    s=re.sub(r'([，,、\s]+)'+NOISE+r'$','',s)
    s=re.sub(r'[嗯呃唔]+(?=[，,。！？；\s]|$)','',s)
    s=re.sub(r'([，,、])[，,、]+',r'\1',s)
    s=re.sub(r'([，,])[，,、]*([。！？])',r'\2',s)
    s=re.sub(r'^(我们|然后|所以|那么|就是|这个|那个)(?:\1)+',r'\1',s)
    s=re.sub(r'(?<=[，。？！])(?:嗯+|呃+|唔+)(?=我们|那么|这个|这里|接下来|大家|首先)','',s)
    s=re.sub(r'(?<![\w])(?:就是说|怎么说呢|然后呢)(?:[，,\s]+)(?=[\u4e00-\u9fff])','',s)
    s=s.strip(' ，,、')
    return '' if re.fullmatch(r'(?:'+NOISE+r'|然后|就是|那么)[。！？,.!?\s]*',s) or not re.search(r'\w',s) else s

# Only use specialised spelling suggestions when several database clues agree.
def database_context(cues):
    text=' '.join(c['text'] for c in cues)
    return bool(re.search(r'mysql|数据库|primary\s*key',text,re.I) and
                re.search(r'约束',text) and re.search(r'主键|外键|空值|唯一性|primary\s*key',text,re.I))

def terms(s):
    for pattern,repl in [
        (r'主件|组件|组建','主键'),(r'外件|外间|外界','外键'),
        (r'微型|微性|唯型|唯性|微信|唯一性','唯一'),(r'飞空|非控','非空')]:
        s=re.sub('(?:'+pattern+')(?=约束)',repl,s)
    s=re.sub(r'foign\s*key','FOREIGN KEY',s,flags=re.I)
    s=re.sub(r'(?<=非空约束)(?:note no[w]?|n down)',' NOT NULL',s,flags=re.I)
    s=s.replace('组建列','主键列').replace('空制。','空值。')
    return re.sub(r'my(?:sql|cql|cyclcle)','MySQL',s,flags=re.I)

def lecture_line(s):
    s=re.sub(r'(^|[，。！？])(?:[oO](?:[kK])?)?好[，,](?=我们|那么|同学们|然后|检查)',r'\1',s)
    s=re.sub(r'(^|[，。！？])(?:对吧)?同学们[，,]',r'\1',s)
    s=re.sub(r'(^|[，。！？])(?:哎|唉|对不对|明白这意思吧|明白吧|对吧|是吧)[，。！？]+',r'\1',s)
    s=re.sub(r'(关于|允许为多个|我们来)\1',r'\1',s)
    s=re.sub(r'(?<=\w)呃(?=[\u4e00-\u9fff])','',s)
    s=s.replace('它呢它','它').replace('如果没有如果有值','如果有值').replace('允许有多个允许为多个','允许为多个')
    s=re.sub(r'呢(?=我们|是|它|，|在|就|要)','',s)
    return s.strip('， ')

TOPIC=re.compile(r'(?:接下来(?:我们)?(?:要|将)?|(?:我们)?再来看|(?:我们)?来看看|本节课(?:我们)?|今天我们|这节课(?:我们)?|首先(?:我们)?|下面我们|最后我们|我们再来|我们来)(?:再来|一起|主要|继续|再|来|先|要|讲解|学习|讨论|介绍|分析|看|讲讲|谈谈|说说|一下|的是|关于|什么是|什么叫|[，,：:\s])*([^，。！？：:；,、?!\n]{2,36})')
NO_TITLE=re.compile(r'就到|到这里|结束|再见|谢谢|同学|大家|对吧|明白|知道|是不是|能不能|这个|那个|一下|怎么|这里|那里|我们|你们|答案|哪个|哪一个|对不对|^它|^那么|^然后|^所以|^如果|^好$|^老师|^OK|^下[一个]|^第.{1,3}题',re.I)
def topic(s):
    if re.search(r'随堂练习|课堂练习|实时效果反馈|课堂测验|随堂测试|课后习题',s):
        return '课堂练习'
    matches=list(TOPIC.finditer(s))
    for m in reversed(matches):
        title=re.split(r'啊|呢|吧|嘛|它|就是|指的是|的定义是|的特点|[（(]|(?<=约束)(?!概述)',m[1])[0].strip()
        if 2<=len(title)<=22 and not NO_TITLE.search(title) and not re.search(r'分别|一共|[几\d]种|的是$',title):
            return title
    return ''

def linked(left,right,gap):
    if gap>3 or TRANS.match(right):return False
    a=left.rstrip('，,。；; ')
    if re.search('只有|只要|如果|一旦|除非|因为|虽然|当.{1,32}时',a[-38:]) and re.match('才|就|则|否则|那么|因此|所以|但是|却|才能|需要',right):return True
    if re.search('[。？！!?]$',left) and not left.endswith(('因为。','为了。','不能。','必须。','可以通过。')):return False
    return bool(OPEN_END.search(a) or re.match(r'^(?:从而|也就是说|并且|以及|才能|使得|所对应的|的情况下)',right))

def transition(left,right,gap,slide=False):
    if linked(left,right,gap):return -5.
    complete=bool(re.search(r'[。！？.!?；;]$',left))
    a,b=set(tokens(left[-90:])),set(tokens(right[:90]))
    distinct=min(len(a),len(b))>=4 and len(a&b)/min(len(a),len(b))<.10
    return (2.3*bool(TRANS.match(right))+1.3*slide+.85*complete+
            min(2,max(0,gap)*.85)+1.0*distinct-.65*left.endswith(('，','、','：')))

def lecture_sections(docs,times,duration):
    if len(docs)>=12 and duration>=60:
        from lecture_flow import sections
        return sections(docs,times,duration)
    if not docs:return [dict(t=0.,title='')]
    events=[]
    recap=False
    for i,x in enumerate(docs):
        title=topic(x['text'])
        if not title:continue
        if i and linked(docs[i-1]['text'],x['text'],x['t']-docs[i-1]['end']):continue
        if title=='课堂练习':recap=False
        if recap and any(title==prev for _,prev in events):continue
        if len(events)>=3 and title.endswith(('回顾','概述','总结','复习')):recap=True
        if duration-x['t']<6:continue
        t=x['t']
        if events and (title==events[-1][1] or t-events[-1][0]<12):continue
        if not events and t<15:t=0.
        events.append((t,title))
    if not events or duration<=12 or (len(events)==1 and events[0][0]==0):
        auto=boundaries(docs,times,duration)
        if events:auto[0]['title']=events[0][1]
        return auto
    if events[0][0]>0:events.insert(0,(0.,''))
    starts=[]
    ts=[x['t'] for x in docs]
    for j,(t,title) in enumerate(events):
        end=events[j+1][0] if j+1<len(events) else duration
        starts.append(dict(t=t,title=title))
        if end-t>175:
            part=docs[bisect.bisect_left(ts,t):bisect.bisect_left(ts,end)]
            last=t
            for a,b in zip(part,part[1:]):
                at=b['t']
                if at-last<55 or end-at<35:continue
                slide=bisect.bisect_right(times,at)>bisect.bisect_right(times,a['t'])
                score=transition(a['text'],b['text'],at-a['end'],slide)
                if score>=2.45 or (score>=1.5 and at-last>115) or (score>=0 and at-last>210):
                    starts.append(dict(t=at,title=''))
                    last=at
    return starts

def excerpts(chunk,title):
    # Keep one extract per source cue so edits still bind to its original time and text.
    if title=='课堂练习':
        questions=[]
        for x in chunk:
            m=re.search(r'(?:如下|下列)?对(.{2,16}?)描述正确的是(?=[AＡ])',x['text'])
            if m:questions.append(dict(x,text=m[0]+'…'))
        if questions:return questions[:2]
    pool=[]
    for x in chunk:
        best=None
        line=x['text']
        if title in line and (intro:=TOPIC.search(line)) and title in intro[0]:
            line=line[intro.start():]
        if title.endswith(('概述','回顾','总结')) and title+'，' in line:
            line=line.split(title+'，',1)[1]
        line=re.sub(r'(?:^|[。！？])(?:[a-zA-Z ]+啊|很显然是[A-D]嘛)，','。',line)
        line=re.sub(r'(?<=约束)(?:primary key|FOREIGN KEY| NOT NULL|unique|check)(?=它|的|用来)','',line,flags=re.I)
        line=line.replace('然后呢保证','保证').replace('主键约束它的特点','主键约束的特点')
        for part in re.split(r'[。！？；\n]',line):
            part=re.sub(r'^(?:方式，|那么|然后|所以|哎|好，|OK|对吧|这里|同学们|明白这意思吧|我们再来看一下|我们再来看)[，, ]*','',part).strip('，, ')
            if len(part)<7 or re.fullmatch(r'.{0,5}约束[ a-zA-Z]*',part) or re.search(r'分别是|我们需要注意|同学看|同学们|对吧|详细的讲解|我们用户|就是唯一约束|明白|对不对|哪个|哪一个|什么叫|什么是|是什么|对吧|是不是|能不能|同学们|怎么做|举个例子|我们再来|这节课|这里大家|答案应该',part):continue
            if '，' in part and '自定义约束条件' in part and '使用者' in part:
                part=part.split('使用者')[-1]
            if '，' in part and re.search('你重复|是吧|唯一嘛|不能还有空',part):
                part=part.split('，你')[0].split('，不能出现多次')[0]
                if '不能还有空' in part:continue
            pieces=[part] if len(part)<=48 else re.split('[，,]',part)
            if len(part)>48 and len(pieces)>1 and len(pieces[0])+len(pieces[1])<36:
                pieces.insert(0,'，'.join(pieces[:2]))
            for p in pieces:
                if len(p)<7 or len(p)>65 or re.search(r'(?:是|一个|可以|无法|或者|允许有|对于|比如说|当中|就是|我们|必须得)$',p):continue
                p=re.sub(r'^(?:就是|首先|那么|但是|我们再来看一下约束概述，)','',p)
                if re.search(r'关形虚壶|^这是.{1,10}的一个作用|^(?:我们要先|也就说|如果|[a-zA-Z ]+由于)|(?:然后|比如|我们|因为|如果|一种|校验的)$|嘛|没有如果|这意思|这个范围|[a-zA-Z]允许|有多个允许|如果有值的话$|首先看|^允许为多个|我们需要|详细的|这个外键|后面啊|现在你|大家|就很好理解|这相当于',p):continue
                score=2*bool(re.search('作用|保证|不允许|不能|必须|用来|是指|定义|唯一|特点|能够|限制|校验|表示|意味着|要求|取决于',p))
                if '通过定义' in p:score+=4
                if title.endswith(('概述','总结','回顾')) and '保证' in p and '限制' in p:score+=10
                score+=4*bool(re.search('作用是保证|特点是|只能出现一次|用来约束|是对表|值必须|不能有空值|参照完整性|保证数据满足',p))
                if '，' in p:score+=.45
                score+=1.5*(title in p)+len(set(tokens(title))&set(tokens(p)))*.6
                score+=1 if 12<=len(p)<=38 else 0
                score-=2*bool(re.search(r'^它|^也就是说|^那|^我|^比如|^和|^这|^你|^所以|^比如说|^这个|^就是|^如果|[a-dA-D]允许',p))
                if best is None or score>best[0]:best=(score,p)
        if best:pool.append((best[0],dict(x,text=best[1]+'。')))
    chosen=[]
    for score,x in sorted(pool,key=lambda z:-z[0]):
        if chosen and (score<2.5 or (len(x['text'])>=7 and x['text'][-7:]==chosen[0]['text'][-7:]) or difflib.SequenceMatcher(None,x['text'],chosen[0]['text']).ratio()>.69):continue
        chosen.append(x)
        if len(chosen)==2 or (title.endswith(('概述','回顾','总结')) and score>10):break
    return sorted(chosen,key=lambda x:x['t']) or rank(chunk,1)


# Sentence reconstruction runs on the filtered view only. Source spans stay editable.
TURN=re.compile(r'(?:接下来(?:我们)?|下面我们|我们再来看|我们来看一下|首先(?:我们)?|最后我们|第二个问题|换个话题|下一[章节]|再来看一下)')
BREAK=re.compile(r'[。！？!?；;]+[”’」』"]*|(?<!\d)\.(?=\s+[A-Z])|(?<=\d)\.(?=\s+[A-Z])')
OPEN_END=re.compile(r'(?:的|一个|一种|比如说|例如|因为|通过|那么|然后|以及|是不是可以|就可以|将要|无法|需要|必须|不能|为了|如果|不允许是|允许有|就是|是指|包括|分别是|是一个|当中的|这个|对于|所谓的|是否|说明|分为|依赖于|相当于|才能|从而|使得|即|，|、|：)$')
NEW_START=re.compile(r'^(?:接下来|下面我们|我们再来看|最后我们|首先|第[一二三四五六七八九十\d]+[章节题]|例如|比如说|举个例子|什么叫|什么是|好[，,]|那么我们|总之|总结|因此|另外|换句话说|对不对|明白|这是|然后呢)')
def continues(left,right,gap):
    if re.match(r'^[^，。]{1,6}负责|^我们决定|^决定|^请.{1,6}提交',right):return False
    if gap<=1.65 and linked(left,right,gap) and not re.search('[？?！!]$',left):return True
    if gap>1.35 or re.search(r'[！？?!；;：]$',left) or NEW_START.match(right):return False
    head=left.rstrip('。.')
    if re.search(r'[，、,:]$',head):return True
    if re.search(r'(?:无法|是不是可以|就是|比如说|允许有|不允许是|是指|通过|分别是|为了|必须|需要|一个|一种)$',head):return True
    if gap>.65:return False
    if head.endswith(('不能','必须要','不应该','的意思是','要注意的是','在于','可以通过','指的是','取决于','分成','首先要','等于')):return True
    if head.endswith('的') and re.match('方式|这样的|约束|时候|条件|含义|作用|结果|定义',right):return True
    if re.match(r'^(?:都具备|和[^，。]{1,8}[、，。]|有重复值出现|这样的一个|所对应的|才能|从而|以及|就会|可以自定义|进行进一步)',right):return True
    if head.endswith('的') and re.match(r'^(?:方法|数据|信息|操作|原理|关系|要求|特征|类型|值|问题|原因|名称|定义|内容|过程|限制|参数|规则|时间|函数|区别|结果|范围|结构|知识|代码|思路|模型|接口|部分|形式|约束|概念)',right):return True
    if head.endswith(('然后','因为','或者','所以','包括','是一个','相当于')):return True
    if re.search('为了.{2,16}(?:出现|问题|情况)$',head) and right.startswith(('我们','可以','需要')):return True
    if left.endswith('。'):return False
    return bool(OPEN_END.search(head) or re.match(r'^(?:而且|并且|也就是|的时候|来实现|而是|的数据|的结果)',right))

# Strong transitions can be inferred even when punctuation is absent.
DISCOURSE=re.compile(r'接着我们|接下来|再举一个例子|举个例子|换句话说|回到刚才|第二个问题|我们来看|下面我们|最后我们|总的来说|总结一下|除此之外|需要注意的是|这意味着|所以我们|那么什么[是叫]|什么叫做')
ASSIGN=re.compile(r'(?:小[\u4e00-\u9fff]|[\u4e00-\u9fff]{1,2}[同老][学师]|[\u4e00-\u9fff]经理)(?=负责|跟进|提交)')
def pause_cuts(c):
    text=c['text']
    if len(text)<15:return set()
    result=set()
    # Two adjacent token timestamps include articulation, so require a strong dip too.
    marks=c.get('clock',[])
    for (prev,t),(pos,u) in zip(marks,marks[1:]):
        if u-t<.62 or pos-prev!=1 or not 6<=pos<=len(text)-5:continue
        left,right=text[:pos],text[pos:]
        if re.search(r'[。；？！!?、：“（]$',left) or re.match(r'[\W的了和与或而就才把被]',right):continue
        if re.search(r'[a-zA-Z0-9]$',left) and re.match('[a-zA-Z0-9]',right):continue
        if OPEN_END.search(left.rstrip('，,')) or continues(left.rstrip('，,'),right,0):continue
        if left.endswith(('，',',')) or re.match('那么|因此|所以|不过|我们|这里|接着|另外|这时|例如|第二|第三|大家|如果|但是|当然|再看|然后',right):
            result.add(pos)
    return result

def split_positions(text,meeting=False):
    cuts={m.end() for m in BREAK.finditer(text)}
    for m in re.finditer(r'[，,](?=那么什么是|我们再来看|接下来我们|下面我们|换句话说|下一[节章])',text):
        cuts.add(m.end())
    for m in TURN.finditer(text):
        pos=m.start()
        if pos and (text[pos-1] in '，,；。！？' or (pos>=8 and text[pos-1] not in '，。！？' and not text[max(0,pos-3):pos].endswith(('那么','然后','下面')))):
            cuts.add(pos)
    for m in DISCOURSE.finditer(text):
        i=m.start()
        if i>=7 and len(text)-i>=6 and not OPEN_END.search(text[:i].rstrip('，,')) and not re.search(r'那么|例如|比如|叫做|说完|让|请|给|“|「|：|、',text[max(0,i-2):i]):
            cuts.add(i)
    for m in re.finditer(r'(?<![，。？！；：])(?=接下来讨论|下一个议题|另一个问题是|我们再来看|最后总结一下|下面讲解|换个话题)',text):
        if m.start()>=6 and not linked(text[:m.start()],text[m.start():],0):cuts.add(m.start())
    if meeting:
        for m in ASSIGN.finditer(text):
            if m.start()>=4 and re.search(r'负责|分配|决定|提交|跟进|完成',text[:m.start()]):cuts.add(m.start())
    # For long unpunctuated speech, prefer a clause boundary over a fixed width.
    for a,b in zip([0]+sorted(cuts),sorted(cuts)+[len(text)]):
        while b-a>60:
            options=[k for k in range(a+12,min(a+43,b-7)) if text[k-1] in '，,' or re.match('但是|因此|所以|也就是说|如果|比如说|而且|同时|另外|那么|我们可以|接下来',text[k:k+6])]
            if not options:break
            a=min(options,key=lambda k:abs(k-a-26))
            cuts.add(a)
    # Avoid isolating short transition words between nearby inferred boundaries.
    good=[]
    for k in sorted(cuts):
        if k>=len(text) or not text[k:].strip():continue
        if good and k-good[-1]<5 and not BREAK.search(text[good[-1]:k]) and text[good[-1]:k].strip(' ，,') in ('那么','好','然后','下面','首先','所以','接下来','我们'):
            continue
        if linked(text[good[-1] if good else 0:k],text[k:],0) and not text[k-1] in "？！!?":continue
        good.append(k)
    return good

def cut_time(c,k,wave):
    start,end=c['start'],c['end']
    marks=c.get('clock') or []
    for pos,t in marks:
        if pos>=k and pos-k<=2:return start+t
    # Old records have a 100 ms RMS envelope, imported subtitles may have none.
    target=start+(end-start)*k/len(c['text'])
    radius=min(.85,(end-start)*.14)
    lo=max(0,math.ceil((target-radius)*10))
    hi=min(len(wave),int((target+radius)*10))
    if hi>lo:
        local=wave[lo:hi]
        peak=max(local)
        if peak and min(local)<peak*.45:
            i=min(range(lo,hi),key=lambda j:wave[j]/peak+.38*abs((j+.05)/10-target)/radius)
            return (i+.5)/10
    return target

def timeline(cues):
    """Build a single subtitle lane in integer milliseconds without editing source cues."""
    i=0
    while i<len(cues):
        a=round(cues[i]['start']*1000)
        j=i+1
        while j<len(cues) and round(cues[j]['start']*1000)==a:j+=1
        stop=max(round(c['end']*1000) for c in cues[i:j])
        if j<len(cues):stop=min(stop,round(cues[j]['start']*1000))
        if stop>a:
            # Simultaneous lines share the available interval in source order.
            group=[]
            for k in range(i,j):
                if group and group[-1]['text']==cues[k]['text']:
                    group[-1]['lastIdx']=k
                else:group.append(dict(cues[k],idx=k,lastIdx=k))
            n=min(len(group),stop-a)
            for p,c in enumerate(group[:n]):
                if p==n-1 and n<len(group):
                    c['text']=' '.join(x['text'] for x in group[p:])
                    c['lastIdx']=j-1
                c.update(start=(a+p*(stop-a)//n)/1000,end=(a+(p+1)*(stop-a)//n)/1000)
                if j-i>1 or c['end']!=cues[i]['end']:c.pop('clock',None)
                yield c
        i=j

def sentences(d,lesson,sql):
    result=[]
    manual=[x['t'] for x in d.get('chapters',[])] if d.get('custom') else []
    for c in timeline(d['cues']):
        i=c['idx']
        text=c['text']
        start,offset=c['start'],0
        inferred=set() if c.get('fixed') else pause_cuts(c)
        boundaries=[] if c.get('fixed') else sorted(set(split_positions(text,not lesson))|inferred)
        for k in boundaries+[len(text)]:
            end=c['end'] if k==len(text) else round(cut_time(c,k,d.get('wave',[])),3)
            if k<len(text) and (end-start<.52 or c['end']-end<.52):continue
            if end<=start:continue
            fragment=text[offset:k]
            s=fragment if c.get('fixed') else polish(fragment)
            if lesson and not c.get('fixed'):
                s=lecture_line(s)
                if sql:s=terms(s)
                if re.fullmatch(r'(?:[oO][kK]?)?好[的了]?[，,]?那?|(?:明白|对)[吗吧]?[？。]?',s) and len(text)>8:s=''
            if s and k<len(text) and not re.search(r'[。！？；，,.!?;”」]$',s):
                strong=k in inferred or DISCOURSE.match(text[k:]) or (not lesson and ASSIGN.match(text[k:]))
                s+='，' if fragment.endswith(('，',',')) and not strong and not re.match('那么什么是|我们再来看|接下来我们|下面我们',text[k:]) else '。'
            row=dict(start=start,end=end,text=s,idx=i,lastIdx=c['lastIdx'])
            if s and result and offset==0:
                prev=result[-1]
                gap=start-prev['end']
                same=bisect.bisect_right(manual,start)==bisect.bisect_right(manual,prev['start'])
                same=same and c.get('origin')==d['cues'][prev['lastIdx']].get('origin')
                if same and not c.get('fixed') and not d['cues'][prev['lastIdx']].get('fixed') and gap>=-.05 and len(prev['text'])+len(s)<=98 and continues(prev['text'],s,gap):
                    l=prev['text'].rstrip('。.')
                    pad=' ' if re.search('[A-Za-z]$',l) and re.match('[A-Za-z]',s) else ''
                    # A decoder break often occurs a few words before a clause ends.
                    comma=s.find('，')
                    if 1<=comma<=14 and len(s)-comma>10 and not l.startswith(('一旦','如果','假如','因为')) and (len(l)+len(s)>42 or s[comma+1:].startswith(('我们','那么','然后','那我'))):
                        at=round(cut_time(c,comma+1,d.get('wave',[])),3)
                        if start+.18<at<end-.5:
                            prev.update(end=at,text=l+pad+s[:comma]+'。',lastIdx=c['lastIdx'])
                            row.update(start=at,text=s[comma+1:])
                        else:
                            prev.update(end=end,text=l+pad+s,lastIdx=c['lastIdx'])
                            s=''
                    else:
                        prev.update(end=end,text=l+pad+s,lastIdx=c['lastIdx'])
                        s=''
            if s:result.append(row)
            start,offset=end,k
    return result

def visible(d,with_hints=True):
    if not d.get('clean',True):return list(timeline(d['cues']))
    lesson=d.get('mode')=='lesson'
    out=sentences(d,lesson,lesson and database_context(d['cues']))
    for x in out:
        x['origin']=d['cues'][x['idx']].get('origin',d.get('captionOrigin',d.get('source','原字幕')))
    pics=[r for r in d['rows'] if not r.get('manual')]
    times=[r['start'] for r in pics]
    if pics and with_hints:
        for x in out:
            r=pics[max(0,bisect.bisect_right(times,x['start'])-1)]
            x['hint']=compare(x['text'],r['text'])
    return out

def fingerprint(t,raw):
    import hashlib
    return hashlib.sha256(f'{t:.3f}|{raw.strip()}'.encode()).hexdigest()[:24]

def documents(d):
    docs=[]
    for c in visible(d,False):
        rows=d['cues'][c['idx']:c['lastIdx']+1]
        raw=''.join(r['text'] for r in rows)
        uid=rows[0].get('uid') if len(rows)==1 and rows[0]['start']==c['start'] else None
        docs.append(dict(t=c['start'],end=c['end'],text=c['text'],source='字幕',raw=raw,
                         key=uid or fingerprint(c['start'],raw)))
    if not docs:
        docs=[dict(t=r['start'],end=r['start'],text=compact(r['text']),source='OCR') for r in d['rows'] if not r.get('manual') and r['text'].strip()]
    return docs

def boundaries(docs,times,duration):
    starts=[0.]
    target=max(16,min(150,duration/6))
    vocab=[set(tokens(x['text'])) for x in docs]
    for i in range(1,len(docs)):
        cur,prev=docs[i],docs[i-1]
        t=cur['t']
        age=t-starts[-1]
        gap=t-prev['end']
        slide=bisect.bisect_right(times,t)>bisect.bisect_right(times,prev['t'])
        shift=bool(TRANS.match(cur['text']))
        left=set().union(*vocab[max(0,i-3):i])
        right=set().union(*vocab[i:i+3])
        distinct=min(len(left),len(right))>=4 and len(left&right)/min(len(left),len(right))<.09
        complete=bool(re.search(r'[。！？.!?；;]$',prev['text'])) or gap>=1.2
        if age<min(7,target*.35) or t>=duration:continue
        quality=transition(prev['text'],cur['text'],gap,slide)
        if quality<0:continue
        if (shift or gap>=8 or (quality>=3.4 and distinct and age>=min(32,target*.42)) or (slide and (complete or distinct) and (age>=target*.5 or duration<=60))
            or (distinct and complete and age>=target*.65)
            or (age>=target and quality>=1.55) or (age>=target*1.8 and quality>=.7)):
            starts.append(t)
    return [dict(t=t,title='') for t in starts]

def heading(chunk,seen,screen=''):
    # Score complete phrases from the entire section, favouring explicit topics.
    freq=collections.Counter(k for x in chunk for k in set(tokens(x['text'])))
    choices={}
    for x in chunk:
        # A short slide heading can run straight into a spoken line after OCR.
        if screen and x['source']=='字幕':
            spoken=re.sub(r'[^\u4e00-\u9fff]','',x['text'])
            for offset in range(min(4,len(spoken)-5)):
                pos=screen.find(spoken[offset:offset+4])
                if pos<0:continue
                label=re.search(r'[\u4e00-\u9fff]{3,16}$',screen[:pos].rstrip())
                if label and label[0] not in seen and set(tokens(label[0]))&set(tokens(spoken)):
                    choices[label[0]]=10
                break
        for clause in re.split(r'[。；！？!?;\n]|(?<!\d)\.(?!\d)',x['text']):
            if not clause.strip():continue
            phrase=INTRO.sub('',clause.strip()).strip(' ，,:：')
            if clause.strip().startswith(('要求','来源','来到','重点是','再生','现在时')):phrase=clause.strip()
            lead=phrase!=clause.strip()
            phrase=re.split('[，,：:]',phrase)[0].strip()
            if not phrase or re.fullmatch(r'(?:大家好|同学们好|谢谢大家|好的?|明白了吗|看这里|没问题|没错|对的|开始吧|这[个里]|我们)',phrase):continue
            explicit=lead and re.search(r'学习|讨论|讲解|介绍|谈谈|讲讲|来看看',clause)
            options=[(phrase,6 if explicit and len(phrase)<=16 else 2 if lead else 0)]
            for pattern,weight in [
                (r'^(?:我们)?(?:决定|确定|同意)(.{3,20})$',5),
                (r'^.{1,8}?负责(.{3,20})$',4),
                (r'^(.{2,15}?)(?:还没有确定|尚未确定|待定|未确定)',5),
                (r'^(.{2,16}?)(?:指的是|是指|就是指|定义为|表示的是|决定了|是(?:一种|一个|每|用来)|可以用)',4),
                (r'^(.{2,16}?)(?:是什么|有哪些|有什么作用)$',5),
                (r'^(?:请大家|请同学们)?课后(.{3,18})$',4)]:
                m=re.search(pattern,phrase)
                if m:options.append((m[1],weight))
            for p,weight in options:
                p=p.strip()
                if len(p)<2 or NO_TITLE.search(p) or p in ('大家','什么','这个','那个','这里','然后','所以','就是','其实','问题','比如','举个例子'):continue
                ts=set(tokens(p))
                score=weight+sum(min(freq[k]-1,3) for k in ts)/max(1,len(ts))+(2 if 4<=len(p)<=14 else 0)-max(0,len(p)-18)*.35
                if len(p)>26:
                    p=p[:25].rsplit(' ',1)[0]+'…'
                if p in seen:score-=8
                choices[p]=max(score,choices.get(p,-100))
    return max(choices,key=choices.get) if choices else ''

def paragraph_break(prev,x,part):
    gap=x['t']-prev['end']
    s=x['text']
    if linked(prev.get("text",part),s,gap):return False
    if gap>=2.2:return True
    if ASSIGN.match(s) and re.search('负责|跟进|提交',part):return True
    if len(part)>=20 and DISCOURSE.match(s) and not part.endswith(('？','?','：')):return True
    if len(part)>=55 and gap>=.45 and not OPEN_END.search(part):return True
    if part.endswith(('，','、','：',',','；')):return False
    if re.search(r'(?:给大家举个例子|举个例子|比如说|如下)[。！]?$|[?？]$',part) and len(part)<102:return False
    if len(part)<32 and (topic(part) or part.endswith(('举个例子。','比如说。'))):return False
    if TRANS.match(s) or TURN.match(s) or re.match(r'^(?:那么什么是|比如说|举个例子|给大家举|比如现在|什么叫|什么是|如下对|第.{1,3}题|总结|换句话说|总之)',s):return True
    if len(part)>=100 or len(part)+len(s)>134:return True
    left=set(tokens(part[-70:]))
    right=set(tokens(s))
    related=bool(left&right)
    return (len(part)>=42 and gap>=.85 or len(part)>=62 and not related or
            len(part)>=50 and re.match('那么|所以|另外|但是|因此|再看',s))

def paragraphs(chunk):
    parts=[]
    prev=None
    for x in chunk:
        s=x['text']
        if prev is None or paragraph_break(prev,x,parts[-1]['text']):
            parts.append(dict(t=x['t'],text=s))
        else:
            pad=' ' if re.search('[a-zA-Z0-9]$',prev['text']) and re.match('[a-zA-Z0-9]',s) or (x['t']-prev['end']>=.7 and re.search(r'\w$',prev['text'])) else ''
            last=prev['text']
            if re.search(r'[\u4e00-\u9fff]$',last) and re.match(r'[\u4e00-\u9fff]',s) and not continues(last,s,0):
                if x['t']-prev['end']>=.7 or NEW_START.match(s):pad='。'
                elif re.match('但是|因此|所以|然后|那么|例如|如果|也就是|而且|同时|不过|接着|另外',s):pad='，'
            parts[-1]['text']+=pad+s
        prev=x
    return parts



def build(d,manual=None):
    legacy=manual is not None and d.get('revision',0)<29 and d.get('custom')
    d['revision']=42
    d.setdefault('clean',True)
    if manual is not None and d.get('custom'):d['chapters']=manual
    cues=visible(d,False)
    rows=d['rows']
    for r in rows:r['speech']=''
    pics=[r for r in rows if not r.get('manual')]
    times=[r['start'] for r in pics]
    links=[[] for _ in pics]
    for c in cues:
        idx=max(0,bisect.bisect_right(times,c['start'])-1)
        if pics:
            links[idx].append(c['text'])
            d['cues'][c['idx']].pop('hint',None)
    for r,lines in zip(pics,links):r['speech']=' '.join(lines)
    docs=documents(d)
    duration=d['duration']
    lesson=d.get('mode')=='lesson'
    automatic=manual is None
    if automatic:manual=(lecture_sections if lesson else boundaries)(docs,times,duration)
    prior={m['t']:m['title'] for m in lecture_sections(docs,times,duration)} if legacy and lesson else {}
    seen=set()
    ds=[r['t'] for r in docs]
    chapters=[]
    for i,m in enumerate(manual):
        t=m['t']
        end=manual[i+1]['t'] if i+1<len(manual) else duration
        chunk=docs[bisect.bisect_left(ds,t):bisect.bisect_left(ds,end)]
        key=rank(chunk,2)
        at=max(0,bisect.bisect_right(times,chunk[0]['t'] if chunk else t)-1)
        screen=re.sub(r'\s*([，。！？；：])\s*',r'\1',compact(pics[at]['text'])[:600]) if pics else ''
        typed='' if automatic else m.get('customTitle',m['title']).strip()
        if lesson:
            if legacy and typed and typed in (prior.get(t),heading(chunk,seen,screen),'章节 '+str(i+1)):
                typed=''
            title=(m['title'] if automatic else topic(chunk[0]['text']) if chunk else '') or f'第 {i+1} 章'
        else:
            title=typed or heading(chunk,seen,screen) or '议题 '+str(i+1)
        if lesson and (title=='课堂练习' or any(len(x['raw'])>45 for x in chunk if 'raw' in x)) and d.get('clean',True):
            key=excerpts(chunk,title)
        seen.add(title)
        label=typed or (f'第 {i+1} 章' if lesson else title)
        chapters.append(dict(t=t,end=end,title=label,customTitle=typed,points=key,paragraphs=paragraphs(chunk)))
    # Include exact cue text rather than guessing names, deadlines or assignments.
    groups={}
    if d.get('mode')=='meeting':
        for source in docs:
            k=classify(source['text'])
            if k!='讨论': groups.setdefault(k,[]).append(source)
    d['chapters']=chapters
    audit=[]
    d['points']=rank(docs,min(8,max(3,math.ceil(len(docs)**.4))),audit)
    if d.get('mode')=='lesson' and len(docs)>3 and len(chapters)>=3:
        count=min(len(chapters),len(d['points']))
        bins=[[] for _ in range(count)]
        for j,c in enumerate(chapters):
            bins[j*count//len(chapters)].extend(c['points'])
        audit=[]
        d['points']=[best for part in bins for best in rank(part,1,audit)]
    d['ranking']=sorted(audit,key=lambda x:x['t'])
    d['groups']=groups

KINDS={'meeting':('决策','待办','待确认','讨论')}

def fields(text):
    # Only accept explicit, short assignments and dates; leave unknowns empty.
    who=re.search(r'(?:^|[，,。；：\s]|由|请)(?:由|请)?([\u4e00-\u9fff]{2,4}|[A-Za-z]{2,20})(?:来)?负责',text)
    owner=who[1] if who and who[1] not in ('谁','大家','我们','你们','有人','安排','需要','人员','专人','相关人员','我来','他来','同学','有人来') else ''
    when=re.search(r'(?:(?:下|本|这)?(?:周|星期)[一二三四五六日天]|今天|明天|后天|本月底|(?:\d{1,2}月)?\d{1,2}[号日])(?:上午|下午|晚上|中午)?(?:\d{1,2}[:：]\d{2}|\d{1,2}点)?(?:之前|以前|前)?',text)
    return owner,when[0] if when else ''

def board(d):
    import hashlib
    mode=d['mode']
    if mode!='meeting':return []
    edits=d.get('annotations',{}).get(mode,{})
    items=[]
    used=set()
    def add(src,kind,section=''):
        t=src['t']
        text=src['text'].strip()
        raw=src.get('raw',text).strip()
        key=src.get('key') or fingerprint(t,raw)
        if key in used or not text:return
        used.add(key)
        change=edits.get(key,{})
        category=change.get('kind',kind)
        who,when=fields(text) if category=='待办' else ('','')
        item=dict(key=key,t=t,edited='text' in change and change['text']!=text,source=src['source'],original=raw,section=section,
                  kind=category,text=change.get('text',text),done=change.get('done',False),
                  checked=change.get('checked',False),owner=change.get('owner',who) if category=='待办' else '',
                  due=change.get('due',when) if category=='待办' else '')
        items.append(item)
    docs=documents(d)
    for x in docs:
        k=classify(x['text'])
        if k!='讨论':add(x,k)
    for x in d['points']:add(x,'讨论')
    if edits:
        docs=docs+documents(dict(d,clean=False))
    for x in docs:
        key=x.get('key') or fingerprint(x['t'],x['text'])
        if key in edits and key not in used:add(x,edits[key]['kind'])
    return sorted(items,key=lambda x:(KINDS[mode].index(x['kind']),x['t']))

def annotate(d,patch):
    item=next((x for x in board(d) if x['key']==patch.get('key')),None)
    if item is None:raise ValueError('原句已改变，请刷新后重试。')
    if patch['kind'] not in KINDS[d['mode']]:raise ValueError('无效分类')
    edit={k:str(patch.get(k,'')).strip() for k in ('text','kind','owner','due')}
    if not edit['text'] or len(edit['text'])>8000 or max(len(edit['owner']),len(edit['due']))>100:raise ValueError('请检查文字长度')
    if edit['text']==item['text'] and not item['edited']:edit.pop('text')
    edit.update(checked=bool(patch.get('checked')),done=bool(patch.get('done')))
    d.setdefault('annotations',{}).setdefault(d['mode'],{})[item['key']]=edit

def outline(d):
    lesson=d['mode']=='lesson'
    lines=['FrameNote '+DISPLAY_VERSION+' · '+('课程笔记' if lesson else '会议纪要'),d['name']]
    if lesson:
        for c in d['chapters']:
            lines.append(f"\n{stamp(c['t'])} – {stamp(c['end'])}  {c['title']}")
            lines.extend(x['text'] for x in c['points'])
        return '\n'.join(lines)
    items=board(d)
    for kind in KINDS[d['mode']]:
        group=[x for x in items if x['kind']==kind]
        if not group:continue
        lines.append('\n'+kind)
        for x in group:
            state='已核对' if x['checked'] else '待核对'
            if kind=='待办':state+=' · 已完成' if x['done'] else ' · 未完成'
            lines.append(f"{stamp(x['t'])}  [{state}] "+(x['section']+'  ' if x['section'] else '')+x['text'])
            if kind=='待办':
                lines.append('负责人　'+(x['owner'] or '未明确')+'　　期限　'+(x['due'] or '未明确'))
            if x['edited'] and x['text']!=x['original']:lines.append('原句　'+x['original'])
    if not items:lines.append('暂无可用文字。')
    return '\n'.join(lines)
