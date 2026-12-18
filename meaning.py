"""Bounded local semantic alignment. Numerical and logical constraints outrank similarity."""
import re,math,unicodedata
from fact15 import grams,flat
from lesson_points import classify,sim,relation_bits,PRACTICAL,CUE
from functools import lru_cache

NUMS='零一二三四五六七八九十'
def standard(text):
    x=unicodedata.normalize('NFKC',text).lower()
    x=re.sub(r'(?<!第)([一二三四五六七八九十])(?=个|条|种|列|次|级|行|组|秒|天|分钟|位|张|人|米|毫秒|小时|项|步|字节|千克)',lambda m:str(NUMS.index(m[1])),x)
    x=re.sub('从零|从第零','从0',x)
    x=re.sub(r'1次(?=至少|至多|最多|最少)','每次',x)
    x=re.sub(r'(?<![0-9])1秒钟?(?:内)?(?=(?:有|包含|为|是)?[0-9]+帧)','每秒',x)
    for pattern,value in [
        ('不超过|最多|不多于|不能超过|不得超过|不能多于|不得多于|不得高于|上限为','至多'),('不少于|不低于|不能少于|不得少于|不得低于|最低为|最少','至少'),
        ('不能够|不得|不允许|无法|不可以|禁止|不要(?!求)','不能'),('不可(?=以|使用|删除|添加|修改|撤销|回滚|省略|执行|访问|读取|提交)','不能'),
        ('只能|只允许|仅允许','仅限'),
        ('允许|能够|可(?=使用|删除|添加|修改|撤销|回滚|省略|执行|访问|读取|提交)','可以'),
        ('必须要|必需|一定要','必须'),('无须|不用|不必(?!须)|无需','不需要'),
        ('缺省','默认'),('之前|以前','前'),('以后|之后','后'),
        ('去除重复|去掉重复|排除重复|删除重复|剔除重复','去重'),
        ('一秒钟|一秒内|每秒钟','每秒'),('使用|利用|采用','用'),
        ('变大|扩大|上升|增加|增大|升高','提高'),('变小|下降|减小|缩小|减少|减低','降低'),
        ('回退|撤销','回滚'),('存储|存放','保存'),('不相同','不同'),('全部|全体','所有'),
        ('缺失|遗漏','缺少'),('清空表中(?:的)?数据','删除所有记录'),
        ('不支持','不能'),('起始位置','开始位置')]:
        x=re.sub(pattern,value,x)
    return re.sub(r'了|那么|这个|一下|我们|大家|就是|其实|可以说|这时候','',x)
def tokens(s):
    return set(re.findall(r'[a-z][a-z0-9_]+',s.lower()))
def values(s):
    return set(re.findall(r'(?<![a-z\d])\d+(?:\.\d+)?(?![a-z\d])',s))
def clauses(s):
    return [z for z in re.split(r'[。；，,！？!?;\n]',s) if len(flat(z))>2]
def guard_keys(s):
    return set(re.findall(r'至少|至多|必须|不需要|不能|不应|不支持|禁止|不会|不可以|默认|只有|除非|仅限|不允许|之前|之后|以上|以下|从0|所有|不可|无须|只需|否则',s))

def signatures(s):
    # Express only the relations actually present in this sentence.
    keys={}
    for axis,plus,minus in [
        ('数量界限','至少','至多'),('方向','左表|左侧|左边','右表|右侧|右边'),
        ('变化方向','提高|越大|越高','降低|越小|越低'),('去重关系','(?<!不)去重','不去重|保留重复|包含重复'),
        ('顺序','(?<!以)前(?=[，,。；、\\s]|$|必须|才能|需要|可以|不能|执行|进行|不|允许)|先于','后(?=[，,。；、\\s]|$|必须|才能|需要|可以|不能|执行|进行|不|允许)|晚于'),
        ('自动或手动','(?<!不)自动','不自动|手动'),('必要性','必须|(?<!不)需要','不需要|可以省略'),
        ('取值范围','(?<!不)大于|高于','(?<!不)小于|低于'),
        ('权限或否定','可以|(?<!不)(?<!不能)支持|(?<!不)允许','不能|无法|不会|不应'),
        ('相同或不同','(?<!不)相同|(?<!不)相等','不同|不相等')]:
        a=bool(re.search(plus,s));b=bool(re.search(minus,s))
        if a!=b:keys[axis]=1 if a else -1
    return keys

def anchors(s):
    return re.sub(r'至少|至多|可以|不能|不会|默认|应该|必须|需要|不同|允许|不|[0-9]+|前|后|提高|降低|自动|手动|这个|如果|这样|[的和是在]', ' ',s)
def link(a,b):
    a,b=standard(a),standard(b)
    ta,tb=tokens(a),tokens(b)
    ag,bg=grams(anchors(a)),grams(anchors(b))
    return (len(ag&bg)>=2 or bool(ta&tb) or (len(ag&bg)>=1 and sim(ag,bg)>.38)) and not (ta and tb and not ta&tb)
def ordering(s,t):
    # Detect the same two operands on opposite sides of a directional predicate.
    # Do not treat unordered conjunctions as directional.
    for pattern in (r'转化为|变成|转换为|转换成|转化成',r'除以|除上',r'先于|早于',r'晚于|后于',
                    r'高于|大于|多于',r'发送给|传给|传输到|发送至',r'依赖于|依赖'):
        a=re.split(pattern,s);b=re.split(pattern,t)
        if len(a)!=2 or len(b)!=2:continue
        left=flat(a[0])[-2:];right=flat(b[0])[-2:]
        if left!=right and min(len(left),len(right))==2 and left in flat(b[1]) and right in flat(a[1]):
            return '关系两端的位置'
    def steps(x):
        m=re.search(r'先([^，,。；]{2,20})[，,]?(?:然后|再|接着)([^，,。；]{2,20})',x)
        return (flat(m[1]),flat(m[2])) if m else None
    a=steps(s);b=steps(t)
    if a and b and a!=b and a==b[::-1]:return '操作顺序'
    return ''

def conflict(source,line):
    a,b=standard(source),standard(line)
    order=ordering(a,b)
    if order:return order
    if not link(a,b):return ''
    # Track each changed quantity separately in a cause-and-effect sentence.
    for noun,direction in re.findall(r'([一-龥]{2})(提高|降低)',a):
        rev='提高' if direction=='降低' else '降低'
        if noun+rev in b and noun+direction not in b and noun+rev not in a:return '变化方向'
    ga,gb=signatures(a),signatures(b)
    for axis,val in ga.items():
        if axis=='顺序' and re.search('一旦|因为|就不能',a) and '不能' in a and '不能' in b and '后' in b:continue
        if axis=='相同或不同' and ('相等' in a)!=('相等' in b):continue
        if gb.get(axis)==-val:return axis
    if values(a) and values(b) and not values(a)&values(b) and sim(grams(anchors(a)),grams(anchors(b)))>.58:
        return '数值'
    for m in re.finditer(r'(不|未|没有|不能|不会|无法|禁止)([\u4e00-\u9fff]{2,5})',a):
        verb=m[2][:2]
        if (verb in b and not re.search('不|未|没有|禁止|无法',b) and
            re.search(r'(?:必须|可以|需要|自动|默认|支持|会|应当|应该)'+re.escape(verb),b)):
            return '肯定与否定'
    return ''

def bindings(source):
    # Learn verb/object associations from locally stated definitions, never an answer table.
    result=[]
    for clause in clauses(standard(source)):
        for m in re.finditer(r'(?<![a-z])([a-z][a-z_]{1,}(?:\s+(?:all|join|by))?)(?![a-z])\s*(?:关键字|命令|语句|函数|子句|操作)?(?:是指|用来|是|用于|用以|负责|指的是|表示|用于实现|意味着|的作用是|指|用作|代表|执行|后面是|可以|用|即|后面跟|指定|控制|控制的是)\s*([\u4e00-\u9fff]{2,12})',clause):
            obj=re.sub('^(?:用来|用以|用|负责|进行|执行|一个|把|将|可以|实现|来|的)','',m[2])
            if len(obj)>=2 and not re.match('可以|用来|我们|一个|实现|通过|就是|进行|操作|这个|数据|两个|表示|命令|需要|当中',obj):
                result.append((m[1],obj[:2]))
    return result
def swapped(src,claim):
    pairs=bindings(src)
    for k,v in bindings(claim):
        if any(k==a and v==b for a,b in pairs):continue
        if any(k==a for a,_ in pairs) and any(v==b for _,b in pairs):
            return '术语与作用可能互换'
    return ''

def ratio(s,t):
    a,b=grams(standard(s)),grams(standard(t))
    return sim(a,b)
def assess(s,t,semantic):
    """Return an alignment strength and a separate conflict reason."""
    a,b=standard(s),standard(t);lex=sim(grams(a),grams(b))
    conflict_note=conflict(s,t) if (lex>.24 or semantic>=.68) else ''
    conflict_note=conflict_note or swapped(s,t)
    if conflict_note:return 0.,conflict_note
    if not t or not flat(a):return 0.,''
    for predicate in ('的单位是','的符号是','的编号是','的名称是','的缩写是','的默认值是'):
        if predicate in a and predicate in b:
            subj,obj=a.split(predicate,1)
            other,val=b.split(predicate,1)
            if not grams(subj)&grams(other) and subj!=other:return .05,''
            if subj==other and flat(obj) and flat(val) and flat(obj) not in flat(val):return 0.,'属性取值'
    strength=max(lex,1. if flat(a) in flat(b) else 0.)
    if semantic>=.67 and (lex>=.11 or semantic>.77):
        strength=max(strength,.43+1.55*(semantic-.67))
    if semantic>=.62 and lex>.24:strength=max(strength,.41)
    rates=r'每([秒时分天周月年])(?:是|为|有|包含|可)?(\d+(?:\.\d+)?)([一-龥])'
    if set(re.findall(rates,a))&set(re.findall(rates,b)):strength=max(.46,strength)
    if values(a)-values(b):strength=min(.36,strength)
    if tokens(a) and not tokens(a)&tokens(b):strength=min(.34,strength)
    if guard_keys(a)-guard_keys(b):strength=min(.37,strength)
    return min(strength,1.),''

class Index:
    def __init__(self,points,claims,stop=None):
        self.ready=False
        self.points=points
        self.matrix=None
        self.claims=claims
        if not points or not claims:return
        try:
            import local_agent
            model=local_agent.Encoder()
            self.matrix=[]
            if stop and stop.is_set():raise InterruptedError('总结已取消')
            q=model.vectors([standard(t) for t in claims])
            for i in range(0,len(points),16):
                if stop and stop.is_set():raise InterruptedError('总结已取消')
                a=model.vectors([standard(z['s']) for z in points[i:i+16]])
                self.matrix.extend((a@q.T).tolist())
            self.ready=True
        except InterruptedError:raise
        except Exception:  # Includes native ONNX Runtime model and CPU failures.
            self.matrix=None
        finally:
            # Do not hold a CPU session between requests.
            model=None
    def cosine(self,i,j):
        return self.matrix[i][j] if self.ready else 0.

def inspect_statement(c,j,index):
    s=c['text'];terms=tokens(s)
    scored=[]
    for i,p in enumerate(index.points):
        score=index.cosine(i,j)
        lex=ratio(p['s'],s)
        scored.append((.57*score+.43*lex if index.ready else lex,i))
    if not scored:return ''
    ranked=sorted(scored,reverse=True)[:5]
    best=index.points[ranked[0][1]]
    c['aligned']=dict(t=best['t'],s=best['raw'])
    c['similarity']=round(index.cosine(ranked[0][1],j),3)
    for _,i in ranked[:3]:
        src=index.points[i]['s']
        if swapped(src,s):return '术语与作用可能互换'
        if ratio(src,s)>.54 or index.cosine(i,j)>.77:
            why=conflict(src,s)
            if why and why in ('自动或手动','必要性','肯定与否定','相同或不同','权限或否定') and ratio(src,s)<.42:
                continue
            if why and not any(ratio(p['s'],s)>.6 and not conflict(p['s'],s) for p in index.points):
                c['aligned']=dict(t=index.points[i]['t'],s=index.points[i]['raw'])
                return why+'与相近讲解可能冲突'
    if swapped('。'.join(index.points[i]['s'] for _,i in ranked),s):
        return '术语与作用可能互换'
    salient=set().union(*(tokens(p['s']) for p in index.points))
    if len(terms-salient)>=2 and ranked[0][0]<.54:return '多个新术语缺乏章节依据'
    if len(flat(s))>14 and ranked[0][0]<(.32 if index.ready else .11):return '与章节要点的对应较弱'
    return ''

def crosscheck(points,index,kept,title):
    """Each point needs support in a single kept claim. Avoid joining unrelated terms."""
    procedural=bool(re.search(PRACTICAL,title))
    choices=[]
    for i,p in enumerate(points):
        src=p['s']
        scores=[]
        for j in kept:
            line=index.claims[j]
            cos=index.cosine(i,j)
            score,why=assess(src,line,cos)
            scores.append((score,cos,why,line))
        support,cos,why,line=max(scores,default=(0.,0.,'',''))
        if len(points)>2 and p['overlap']==0 and cos<.74 and len(src)<20 and support<.8:
            support=min(.18,support)
        p['wordStatus']=p['status']
        p['related']=line
        p['semantic']=round(cos,3) if index.ready else None
        p['strength']=round(support,3)
        p['qualifiers']=[v for v in p['qualifiers'] if standard(v) not in standard(line)]
        if support>=.41 and not p['qualifiers']:
            p['status']='match'
        elif support>=.19 or p['overlap']>=.17:
            p['status']='partial'
        else:p['status']='weak'
        p['why']=why+'待核对' if why else ('条件可能不完整' if p['qualifiers'] else
            '表述相近' if p['status']=='match' else '依据较少' if p['status']=='weak' else '仅部分对应')
        if p['status']=='match':continue
        role=p.get('role',classify(src))
        if role=='举例' or (role=='操作' and not procedural):continue
        if re.search('什么意思|我现在|我说了|实话|我再|那这个|自己试|课后|看一下|好理解|对不对|是不是|答案是|切换到|我们来|我们再|下节课|这道题|想一想|看到了|选项|题目|[？?]|[ABCD][一二三四0-9]个',src):continue
        value=p.get('score',0)+.8*bool(re.search(CUE,src))+.85*bool(p['qualifiers'])-2.6*support-.55*p['rank']
        if '可以省略' in src and '省略' not in line:value+=.6
        if len(points)>4 and (value<3.35 or (support>=.28 and not p['qualifiers'])):continue
        choices.append((value,i))
    reminders=[]
    for _,i in sorted(choices,reverse=True):
        z=points[i]
        if any(y['chapter']==z['chapter'] or ratio(y['s'],z['s'])>.47 for y in reminders):continue
        reminders.append(z)
        if len(reminders)==2:break
    return reminders
