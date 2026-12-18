"""Short, local evidence for assertions that a distributional embedding can confuse."""
import re
from lesson_points import repair,sim
from fact15 import grams

def slim(s):
    s=re.sub(r'[\s\`，,。]|当中|的话|这个|那个|一下|我们|它|还会|也会|其中|之间的|的|两个|是|那些|全部|关键字|语句','',s.lower())
    return re.sub('不允许|无法|不能够|不可以|禁止','不能',s)

def sides(s):
    # A label is meaningful only in the scope of its own comparison.
    out=[]
    for m in re.finditer(r'(?=([左右][\u4e00-\u9fff]{1,4}?)(?:显示|查询|用于|保留|返回|操作|控制|作用于|读取|写入|包含|，|,|并且|而且|后)([^。；]{0,62}))',s):
        body=re.split(('左' if m[1][0]=='右' else '右')+re.escape(m[1][1:]),m[2])[0]
        for a in re.finditer(r'([A-Za-z])(?:表|组|类|端|通道|区|点)(?:当中|中)?(?:的|那些)?(不匹配|未匹配|多余|剩余|缺失|额外)',body):
            out.append((m[1],a[2].replace('未匹配','不匹配'),a[1].lower()))
    return out

def subjects(s):
    return re.findall(r'([一-龥]{2,4}(?:性|模式|机制|算法|事务|结构|协议|模型|效应|定律|法则|定理|策略|方式|连接))(?=是|要求|用于|负责|保证|意味着|指|确保|表示|需要|具有)',s)

class Guard:
    def __init__(self,rows,title,duration):
        self.evidence=[]
        self.lookup={}
        self.title=title
        for x in rows:
            if x['t']>.6*duration and re.search('随堂测试|实时效果反馈|下列选项|这道题|作业题',x['text']):break
            line=repair(x['text'],title)
            if not line or re.search(r'是否|为什么|能不能|是不是|吗[，。]|[？?]',line):continue
            self.evidence.append((line,slim(line),x))
            for a,b,c in sides(line):
                self.lookup.setdefault((a,b),{}).setdefault(c,x)
        # A comparison may be split at the comma by the subtitle track.
        for (line,_,x),(continuation,_,y) in zip(self.evidence,self.evidence[1:]):
            if not x['text'].endswith(('，',',')) or y['t']-x.get('end',x['t'])>5:continue
            joined=line+'，'+continuation
            for a,b,c in sides(joined):
                self.lookup.setdefault((a,b),{}).setdefault(c,dict(x,text=x['text']+y['text']))
        self.full='。'.join(z for _,z,_ in self.evidence)
        self.vocab=grams(self.full)
        self.limit=[]
        for _,z,x in self.evidence:
            for m in re.finditer(r'(?=(不支持|不需要|不能|不得|无需|不要求|不会|支持|必须|需要)([\u4e00-\u9fffA-Za-z]{2,16}))',z):
                if z[:m.start()].endswith(('不','没','未')):continue
                self.limit.append((m[1],m[2],z,x))

    def check(self,s):
        v=slim(s)
        for a,b,c in sides(s):
            seen=self.lookup.get((a,b),{})
            if len(seen)==1 and c not in seen:
                return '左右对象与讲解中的对应关系不同',next(iter(seen.values()))
        opposite={'支持':['不支持'],'不支持':['支持'],'需要':['不需要','无需','不要求'],'必须':['不需要','无需','不要求'],'不需要':['必须'],'无需':['必须']}
        for m in re.finditer(r'(不支持|不需要|无需|支持|必须|需要)([\u4e00-\u9fffA-Za-z]{2,16})',v):
            k,target=m.groups()
            prefix=v[:m.start()]
            if prefix.endswith(('不','没','不能','未','是否')):continue
            matches=[]
            for key,obj,line,x in self.limit:
                if not obj.startswith(target[:3]) or len(target)<3:continue
                if not prefix or not (grams(line)&grams(prefix)):continue
                matches.append((key,x))
            if any(key==k for key,_ in matches):continue
            for key,x in matches:
                if key in opposite[k]:return '同一对象的支持或必要条件相反',x
        # Filter an absolute assertion when its supposedly required operation
        # or result has no local support at all. Do not reverse it automatically.
        m=re.search(r'(?:不会|不需要|不能|无法|不允许|允许|必须|一定要|绝对|永远)(?:再|进行|在)?([一-龥]{3,10})',v)
        if m and len(grams(m[1])&self.vocab)==0:return '限制条件缺少讲稿依据',None
        if '不需要' in v and '不需要' not in self.full and '无需' not in self.full and '可以省略' not in v:
            target=v.split('不需要',1)[1][:6]
            if any(w in self.full for w in grams(target)):return '讲稿提到相关操作，未找到无需执行的依据',None
        if '不会' in v and not re.search('不会|不能|无法|没有|不存在|不是|避免|不允许|不可能',self.full):
            return '未找到该否定结论的明确依据',None
        names=subjects(s)
        if len(names)==1 and len(s)>13:
            term=names[0]
            body=re.split('用于|负责|要求|保证|意味着|确保|表示|是',s.split(term,1)[1],maxsplit=1)[-1]
            words=grams(slim(body))-grams(slim(term))
            if len(words)>=5:
                scores=[]
                for i,(line,z,x) in enumerate(self.evidence):
                    if term not in line:continue
                    nearby=''.join(y for _,y,r in self.evidence[max(0,i-2):i] if x['t']-r['t']<=14)+z+''.join(y for _,y,r in self.evidence[i+1:i+3] if r['t']-x['t']<=14)
                    scores.append((len(words&grams(nearby)),i))
                if scores:
                    hits,i=max(scores)
                    if hits<.25*len(words) and len(words&self.vocab)>=.45*len(words):
                        return '术语与解释分属不同讲解，请核实对应关系',self.evidence[i][2]
        return '',None

    def replacements(self,s,reason,x):
        """Use short source clauses only for directly contradicted bindings."""
        if not x:return []
        if reason.startswith('同一对象'):
            refs=[x]
        elif reason.startswith('左右对象'):
            refs=[]
            for a,b,c in sides(s):
                seen=self.lookup.get((a,b),{})
                if len(seen)==1:refs.append(next(iter(seen.values())))
        else:return []
        result=[]
        for r in refs:
            raw=r.get('original',r['text'])
            t=repair(r['text'],self.title)
            if re.search('是不是|是否|为什么|怎么|[？?]|上节课|练习题|作业|选项',t):continue
            t=re.sub('^(?:需要注意|请注意|那么|注意的是|需要注意的是)[，,]','',t)
            if reason.startswith('左右对象'):
                t=re.sub(r'([左右]侧，)[^，。]{4,}，(?=(?:同时)?还)',r'\1…',t)
            if len(t)>82 or len(t)<8 or any(t==p['s'] for p in result):continue
            result.append(dict(t=r['t'],s=t,raw=raw,cleaned=True))
        return result[:2]
