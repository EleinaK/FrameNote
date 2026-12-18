"""Lightweight local consistency checks. Abstain on unsafe claims, never invent repairs."""
import re
from lecture_flow import compact,terms,DEFINE,LOGIC,BAD,PROMO,CHAT,OPEN,BOUND,cos
def signature(s):
    return re.sub(r'[\s，,。！!?？；;“”"‘’\x60]','',compact(s)).casefold()
COMPARE=re.compile(r'([A-Za-z_]\w*?|\d+(?:\.\d+)?)\s*(<=|>=|==|!=|<|>)\s*(\d+(?:\.\d+)?|[A-Za-z_][A-Za-z0-9_]*)',re.ASCII)
IDENT=re.compile(r'(?<![a-z0-9_])([a-zA-Z]\w*_\w+|[a-zA-Z]{2,}[A-Z]\w*|[a-zA-Z_][a-zA-Z0-9_]+(?=\s*\())',re.ASCII)
class Screen:
    def __init__(self,rows,title):
        self.source=compact(title)+'\n'+'\n'.join(compact(r['text']) for r in rows)
        self.lang=bool(re.search(r'python|pycharm|字典|布尔|函数|代码|运算符|控制台|编程|程序|条件语句|类的|子类',self.source,re.I))
        self.flat=signature(self.source)
        self.tokens=set(re.findall('[a-zA-Z_][a-zA-Z0-9_]*',self.source.lower()))
        self.compare=set(COMPARE.findall(self.source))
    def risk(self,s):
        if PROMO.search(s) or re.search('任意复制|点击关注|下个视频|回复.{0,7}获取',s):return '含有无关的宣传或课尾引导'
        if len(BAD.findall(s))>=2:return '疑似识别乱码'
        if s.count(chr(96))%2==1 or chr(96)*3 in s:return '代码片段不完整'
        line=compact(s)
        if re.search(r'(?i)(?:pip |npm |sudo |conda |python -m )',line) and signature(line) not in self.flat:
            return '命令参数在原讲解中缺少直接依据'
        for a,op,b in COMPARE.findall(line):
            if (a,op,b) not in self.compare and any(q==a and v==b for q,_,v in self.compare):
                return '比较符号与讲解不一致'
        if re.search(r'必须是|必须为|只能是|不得为|一律是',line):
            q=re.search(r'(?:必须是|必须为|只能是|不得为|一律是)\s*([\w]{2,6})',line)
            if q and not re.search(r'(?:必须|只能|不得|一律).{0,7}'+re.escape(q[1][:2]),self.source):
                return '原文没有支持这一排他性限制'
        if re.search('折射|偏向法线|光在不同介质|光速在不同|光斜射|射入水中|光线偏向',line) and not re.search('折射|法线|光速|介质|斜射',self.source):
            return '可能混入示例内容'
        if not self.lang:return ''
        for key in IDENT.findall(line):
            if key.lower() not in self.tokens and key.lower().replace('_','') not in self.flat.replace('_',''):
                return '未能核实标识符 '+key
        if re.search('字典|键值对',self.source) and re.search('键(?:名)?[与和、]值.{0,9}(?:引号|分号|等号)|键.{0,9}必须是.{0,7}列表|列表.{0,4}是不可变',line):
            return '键值或类型描述可能与代码语法冲突'
        low=line.lower()
        if re.search('字典|键值对',self.source) and re.search('键(?:名)?[与和、]值之间(?:使用|用|通过|以)(?:[圆方花尖]括号|逗号|句号|空格|等号)',line):
            return '键值对应与条目分隔可能混淆'
        if re.search(r'(?<![a-z])(?:and\s*(?:和|或|、|与)\s*or|or\s*(?:和|或|、|与)\s*and)(?![a-z])',low):
            if len(re.findall(r'(?<![a-z])(?:and|or)(?![a-z])',low))==2 and re.search(r'只要|必须全|只需一个|都为真|同时为真|任一为',low):
                return '不同逻辑运算符共用同一判断规则，需分别核对'
        if re.search(r'(?<![a-z])or(?![a-z]).{0,12}(?:只有|必须|需要).{0,5}(?:所有|全部|全都).{0,7}(?:为真|true)',low) and not re.search('and|not',low):
            return '逻辑或的条件范围可疑'
        if re.search(r'(?<![a-z])and(?![a-z]).{0,10}只要.{0,8}(?:一个|任一).{0,6}(?:为真|true).{0,6}(?:为真|true)',low) and 'or' not in low:
            return '逻辑与的条件范围可疑'
        if re.search(r'父目录.{0,13}(?:双斜杠|[用为是]\s*["\x60]?[\\/](?:["\x60,，]|$))|无(?:任何)?(?:异常|错误).{0,11}执行\s*[\x60]?except|没有(?:产生)?(?:任何)?(?:错误|异常).{0,11}执行\s*[\x60]?except',low):
            return '操作符或控制分支需回看原讲解'
        if re.search('默认.{0,8}open.{0,12}自动关闭|open.{0,8}默认.{0,8}自动关闭',low) and 'with' not in low:
            return '自动行为可能遗漏上下文条件'
        return ''
    def supported_number(self,line,ref):
        q=signature(line)
        return len(q)>8 and bool(re.search(r'\d',q)) and q in signature(ref.get('s',''))
    def supplements(self,points,kept,claims):
        # Only recover tightly supported teaching relations. Keep attributions visible.
        remain=325-sum(map(len,kept));count=0
        seen=set()
        def merit(p):
            s=p['s']
            return (p['score']+1.7*bool(LOGIC.search(s))+bool(DEFINE.search(s))
                    -3*p.get('strength',0)-1.4*bool(CHAT.search(s))-len(s)/90)
        for p in sorted(points,key=merit,reverse=True):
            if count>=(2 if sum(len(x) for x in kept)<105 else 1) or remain<22:break
            s=p['s']
            if not p['used'] or p['chapter'] in seen or not 13<=len(s)<=min(78,remain-7):continue
            if p.get('status')=='match' and not p.get('qualifiers'):continue
            if not (DEFINE.search(s) or LOGIC.search(s)):continue
            if re.search(r'欢迎|Hello|#|[|《》]|[äüß]|大家|点击|鼠标|关注|试试|这里|头像|那个|图标|官网|人家|时不时|回复|说起|运行一下|很简单|随便|(^|，)(?:当|那|如果).{1,7}$',s):continue
            if CHAT.search(s) or len(s)<16 or re.search('^(表示|还有|都是|其实|也|比如|像|可以看到|虽然|但|另外|这|那|要不然|所以|里面|也就是|他们|她们|当中|而|然后|一个|因为|除非|需要注意的是$)',s):continue
            if p['score']<4 and kept and not LOGIC.search(s):continue
            if self.risk(s) or BAD.search(s) or OPEN.search(s) or BOUND.match(s):continue
            if re.search(r'这[个里样种]|那[个里样种]|比如|怎么|为什么|我们|咱们|你|大家|[?？]|(?:首先|然后|接下来|当然|刚才)|_{2,} |[a-zA-Z]一[a-zA-Z]|(?:时|的|到|就|当|条件|这个|一种|接着|但|而|在|向)$',s):continue
            last=re.split('[，,。；;]',s)[-1]
            if re.search('如果|假如|一旦|只有|只要|即使|虽然|当.{2,14}时$',last) and not re.search('就会|那么|必须|才能|则会|就要|就不能|就可以|否则|则不',last):continue
            if re.search('^(?:直接|应该对|许多|它|除了|只是|如何|由于|获得了|运行句话|而且|当时|先把)|(?:里面|下去|的时候|的话|然后|这个|但如果|除了.{0,7}|对于.{0,7}|结束后|需要|一旦|的条件)$',s):continue
            v=terms(s)
            if any(cos(v,terms(x))>.55 or signature(s) in signature(x) for x in kept):continue
            if any(c['action']=='check' and cos(v,terms(c['text']))>.60 for c in claims):continue
            if p.get('strength',0)>.28 and not p.get('qualifiers'):continue
            tag='【讲稿摘录】'+s+'。'
            kept.append(tag);seen.add(p['chapter']);remain-=len(tag);count+=1
            claims.append(dict(text=s,notes=['补回未覆盖的讲稿依据'],action='quote',nearest=dict(t=p['t'],s=p['raw']),
                               replacement=[dict(t=p['t'],s=s,cleaned=True)]))
