"""Standard-library only lecture evidence selector and claim checks. No lesson IDs, answer tables or networks."""
import re,math,unicodedata
from collections import Counter
from difflib import SequenceMatcher
from lex15 import norm

def flat(s):return ''.join(re.findall(r'[a-z0-9\u4e00-\u9fff]+',unicodedata.normalize('NFKC',s).lower()))
def grams(s,n=2):
    s=flat(s)
    return {s[i:i+n] for i in range(len(s)-n+1)}
def ratio(a,b):return len(a&b)/max(1,min(len(a),len(b)))
def count(pattern,s,cap=3):return min(cap,len(re.findall(pattern,s,flags=re.I)))
def sanitize(s):return s.replace('<|','〈|').replace('|>','|〉')
def clean(s,title):
    s=s.replace('\n','，')
    if re.search('SQL|数据库|数据表|事务|索引|连接|查询|函数|约束|修改表|Navicat',title,re.I):
        s=norm(s,title)
        for p,q in [
         ('(?<![a-z])(?:my ?circle(?:cle|qcle)?|mycicle|mycil|mysco|mycl|myseql|myecqco)(?![a-z])','MySQL'),
         ('(?:group|girl|g柔|gl|g劳) ?by','GROUP BY'),('(?:of ?set|off ?set|of赛特)','OFFSET'),
         ('(?<![a-z])(?:iner|inner) join','INNER JOIN'),('(?:sqq?|scle|select|cq)(?=9[29])','SQL'),
         ('where[纸词子此]句|(?:well|we尔|威尔|维尔)[纸词子此]句','WHERE 子句'),
         ('外键约束|外间约束','外键约束'),('关[行形型]数据库','关系型数据库'),('(?<![a-z])ro[lw]* ?back','ROLLBACK'),
         ('(?<![a-z])sta(?:rt?|大) ?transaction','START TRANSACTION'),('(?<![a-z])(?:sellect|slect|selle[c]?t|select)(?![a-z])','SELECT')]:
            s=re.sub(p,q,s,flags=re.I)
        if '事务' in title:s=re.sub('张读|张毒|脏毒','脏读',s).replace('隐视','隐式')
        if '连接' in title or '多表' in title:
            s=re.sub(r'(?:迪|低|抵|笛|地|[dD][Ee]?c?)\s*卡尔(?:乘[积绩机级]|成[绩机级]|形成机|成绩|乘基|成基)','笛卡尔积',s)
            s=s.replace('表明的包表别名','表别名')
    s=re.sub(r'同学们?|对吧|好理解吧|明白这(?:个)?意思吧|我们来看一下|我们再来看一下|我们再来讲解一下|咱们|是不是啊|OK好|那么|然后呢|看到了吗|[啊哎呃嗯呀啦]','',s)
    s=re.sub(r'[，。、,！？?]{2,}','，',s)
    return sanitize(s.strip('，。、？！, \t'))
DEFINE=r'是指|意思是|指的|称[为之]|叫做|就是|包含|作用|用来|表示|关键字|分为|分别|意味着|定义|目的是|原理|区别|分成|主要'
COND=r'如果|只有|不支持|必须|不能|不允许|不会|不得|没有|否则|才能|不可以|需要|除非|前提|要求|注意|默认|条件|至少|允许|只要|当.+时'
OP=r'可以|使用|需要|通过|处理|关键字|语句|选择|提供|语法|执行|返回|结果|第一|第二|实现|用于|保证|对应|前面|后面'
NOISE=r'看一下|明白|看到|这里|运行|大家|打开|光标|我[们会要想]|看这个|题目|这个东西|怎么办|就是这个|是不是|这儿|双击|没有问题|怎么去|这道题'
EXAMPLE=r'例如|示例|比如|假设|假如|案例|举例|事例'
QUIZ=r'实时效果反馈|课堂测验|本节练习|随堂练习|随堂测试|课后作业|今天就讲到|下节课我们|这道题的答案'
def candidates(title,rows,duration):
    cleaned=[];freq=Counter();tg=grams(re.sub(r'^(?:\s*\d+[.、_ ]+)?','',title))
    for idx,r in enumerate(rows):
        t=float(r['t']);a=r['text']
        if not a.strip():continue
        if t<duration*.14 and re.search('上节课|前一节|上次课|之前的课程',a):continue
        if t>duration*.60 and re.search(QUIZ,a):break
        if re.search('答案是|这个题的|选择题|我们这节课就|谢谢观看',a):continue
        s=clean(a,title)
        if len(s)<3:continue
        cleaned.append((idx,t,s));freq.update(grams(s))
    chunks=[]
    if not cleaned:return []
    for i,(idx,t,s) in enumerate(cleaned):
        end=i
        while end+1<len(cleaned) and end-i<3 and len(s)<49:
            _,nt,b=cleaned[end+1]
            if nt-cleaned[end][1]>18 or len(b)+len(s)>110:break
            end+=1;s+='，'+b
        if len(s)<9 and len(cleaned)>1:continue
        s=s[:118];n=len(s);ts=grams(s)
        if not ts:continue
        rep=sum(math.log(1+freq[z]) for z in ts)/len(ts)
        feats=[count(DEFINE,s),count(COND,s),count(OP,s),count(NOISE,s),count(EXAMPLE,s),
               count('[a-zA-Z]{3,}',s),count(r'\d+',s),count(r'就是|这个|那个|还有|的话|然后|的话|它的',s),
               len(ts&tg)/max(1,len(tg)),rep,min(90,n)/60,len(ts)/max(1,n),
               float(t<duration*.2),float(t>duration*.85),count('呢|什么|为什么|如何',s),
               count('正确|错误|重复|不能|注意|不同|区别|相同|允许|保证|总结|前提',s),
               count('首先|其次|第一|第二|前面|后面|左侧|右侧|一旦|如果|只要|当.{1,15}时',s),
               float('，' in s),float(bool(re.match('所以|然后|好|比如|我|这|他|这里|那么|对|然后',s)))]
        chunks.append(dict(t=t,end=cleaned[end][1],i=idx,j=cleaned[end][0],s=s,feat=feats,bits=ts))
    return chunks
def rank(candidates,head,duration,cap=790):
    if not candidates:raise ValueError('可用的讲解内容太少')
    for a in candidates:
        a['score']=sum((x-u)*w for x,u,w in zip(a['feat'],head['mu'],head['coef']))
    pool=sorted(candidates,key=lambda a:-a['score'])[:450]
    selected=[];remaining=cap;bins=set()
    while pool and remaining>10 and len(selected)<16:
        pick=None;top=-1e6
        for a in pool:
            if len(a['s'])+1>remaining:continue
            b=int(a['t']*8/max(duration,1))
            div=max((ratio(a['bits'],z['bits']) for z in selected),default=0.)
            v=a['score']-head['novelty']*div+head['spread']*(b not in bins)
            if v>top:pick=a;top=v
        if pick is None:break
        selected.append(pick);remaining-=len(pick['s'])+1;bins.add(int(pick['t']*8/max(duration,1)))
        pool=[a for a in pool if a['j']<pick['i'] or a['i']>pick['j']]
    if not selected:raise ValueError('无法形成有效的讲稿片段')
    return [dict(t=x['t'],end=x['end'],i=x['i'],j=x['j'],s=x['s']) for x in sorted(selected,key=lambda x:x['t'])]
def extract(title,rows,duration,head):
    return rank(candidates(title,rows,duration),head,duration)
def evidence(facts):
    return '\n'.join(x['s'] for x in facts)
