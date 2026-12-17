"""Local evidence retrieval with deterministic task routing and optional CPU embeddings."""
import sqlite3,threading,re,unicodedata,heapq,time
from contextlib import closing
from engine import HERE
import digest,study
from collections import Counter
import numpy as np

def clean(text):
    return re.sub(r'[\s，。！？；、,;?!:：…“”‘’（）()]+','',unicodedata.normalize('NFKC',text).lower())

class Encoder:
    """BERT word pieces, CLS pooling, L2 normalization. No model-hub or HTTP client."""
    def __init__(self):
        import onnxruntime as ort
        ort.disable_telemetry_events()
        path=HERE/'semantic'
        self.vocab={t:i for i,t in enumerate((path/'vocab.txt').read_text(encoding='utf8').splitlines())}
        opt=ort.SessionOptions()
        opt.intra_op_num_threads=opt.inter_op_num_threads=1
        opt.enable_cpu_mem_arena=False
        opt.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
        for key in ['intra_op','inter_op']:opt.add_session_config_entry('session.'+key+'.allow_spinning','0')
        self.session=ort.InferenceSession(str(path/'encoder.onnx'),sess_options=opt,providers=['CPUExecutionProvider'])
    def tokens(self,text):
        v=self.vocab
        ids=[v['[CLS]']]
        for w in re.findall(r'[a-z0-9]+|[^\s]',unicodedata.normalize('NFKC',text[:400]).lower()):
            if w in v:ids.append(v[w])
            elif len(w)>64:ids.append(v['[UNK]'])
            else:
                start=0
                parts=[]
                while start<len(w):
                    for j in range(len(w),start,-1):
                        piece=('##' if start else '')+w[start:j]
                        if piece in v:
                            parts.append(v[piece])
                            start=j
                            break
                    else:
                        parts=[v['[UNK]']]
                        break
                ids.extend(parts)
            if len(ids)>=95:break
        return ids[:95]+[v['[SEP]']]
    def vectors(self,texts):
        result=[]
        for i in range(0,len(texts),4):
            ids=[self.tokens(t) for t in texts[i:i+4]]
            length=max(map(len,ids))
            x=np.array([a+[0]*(length-len(a)) for a in ids],np.int64)
            z=self.session.run(None,dict(input_ids=x,attention_mask=(x!=0).astype(np.int64),token_type_ids=np.zeros_like(x)))[0][:,0,:]
            result.append(z/np.maximum(np.linalg.norm(z,axis=1,keepdims=True),1e-8))
        return np.vstack(result)

def sources(d):
    yield 0,'视频',d['name']
    cues=digest.visible(d,False)
    for c in cues:yield c['start'],'字幕',c['text']
    for r in d['rows']:
        if r['text']:yield r['t'],'课件',digest.compact(r['text'])
        if r['note']:yield r['t'],'手记',r['note']
    items=digest.board(d)
    guide=study.build(d,cues,items)
    for ch in guide['sections']:
        yield ch['t'],'章节',ch['title']
        for n in ch['notes']:
            label=n['tag'] if not d['mode']=='lesson' else '笔记'
            text=n['text']
            if label=='待办':
                parts=[n.get('owner'),n.get('due'),'已完成' if n.get('done') else '待完成']
                text+='　'+' · '.join(filter(None,parts))
            yield n['t'],label,text
    for n in guide['summary']:yield n['t'],'概要',n['text']

def setup(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS clips40(id TEXT, t REAL, kind TEXT, text TEXT, norm TEXT);
    CREATE INDEX IF NOT EXISTS ix40 ON clips40(id);
    CREATE TABLE IF NOT EXISTS ready40(id TEXT PRIMARY KEY);
    CREATE TRIGGER IF NOT EXISTS invalidate40 AFTER INSERT ON library BEGIN
        DELETE FROM clips40 WHERE id=new.id;
        DELETE FROM ready40 WHERE id=new.id;
    END;
    CREATE TRIGGER IF NOT EXISTS remove40 AFTER DELETE ON library BEGIN
        DELETE FROM clips40 WHERE id=old.id;
        DELETE FROM ready40 WHERE id=old.id;
    END;
    CREATE TRIGGER IF NOT EXISTS update40 AFTER UPDATE ON library BEGIN
        DELETE FROM clips40 WHERE id=old.id;
        DELETE FROM ready40 WHERE id=old.id;
    END;''')

def index(db,load,scope):
    # A new transaction per record bounds RAM and keeps unrelated projects available.
    sql='SELECT id FROM library WHERE id NOT IN (SELECT id FROM ready40) AND (?="" OR id=?)'
    for k, in db.execute(sql,(scope,scope)).fetchall():
        with db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM library WHERE id=?',(k,)).fetchone():continue
            d=load(k)
            db.execute('DELETE FROM clips40 WHERE id=?',(k,))
            db.executemany('INSERT INTO clips40 VALUES (?,?,?,?,?)',
               ((k,t,kind,text,clean(text)) for t,kind,text in sources(d) if text.strip()))
            db.execute('INSERT OR REPLACE INTO ready40 VALUES (?)',(k,))

def plan(query,mode):
    if mode=='literal':return '检索',[],query
    for action,pattern,tags in (
        ('待办','谁负责|任务|分工|待办|负责人|截止|要做什么',['待办']),
        ('决策','决策|决定了什么|会议结论|做了哪些决定',['决策']),
        ('待确认','未解决|待确认|还没确定|悬而未决',['待确认']),
        ('概览','总结一下|内容概览|总结这|主要讲|讲了什么|重点是什么|核心内容|主要内容',['概要'])):
        if re.search(pattern,query):
            qualifiers=re.findall(r'小(?!组|结|节|型)[\u4e00-\u9fff]|周[一二三四五六日天]|明天|今天|下周|本周|已完成|待完成',query)
            return action,tags,'' if action=='概览' else ' '.join(qualifiers)
    return '问答',[],re.sub('请问|帮我找一下|帮我找|哪里讲了|哪一节课|老师|视频中|什么是|是什么|有哪些|怎么理解|的区别|什么意思|[？?]','',query).strip() or query

def excerpt(text,q):
    if len(text)<=230:return text
    i=max(0,text.lower().find(q.lower())-50)
    return ('…' if i else '')+text[i:i+230]+('…' if i+230<len(text) else '')

lock=threading.Lock()
def respond(path,load,request):
    q=str(request.get('q','')).strip()
    if not clean(q) or len(q)>140:raise ValueError('请输入 1 至 140 个字符')
    scope=request.get('id') or ''
    if scope and not re.fullmatch('[0-9a-f]{32}',scope):raise ValueError('无效视频')
    action,kinds,topic=plan(q,request.get('mode','literal'))
    words=[clean(w) for w in topic.split() if clean(w)]
    with lock,closing(sqlite3.connect(path,timeout=15)) as db:
        index(db,load,scope)
        names=dict(db.execute("SELECT id,json_extract(data,'$.name') FROM library"))
        filters=['(?="" OR id=?)']
        args=[scope,scope]
        if kinds:
            filters.append('kind=?');args+=kinds
        else:filters.append("kind!='概要'")
        if action!='问答':
            for word in words:
                filters.append('instr(norm,?)>0')
                args.append(word)
        sql='SELECT id,t,kind,text,norm FROM clips40 WHERE '+' AND '.join(filters)+' ORDER BY rowid DESC'
        if action!='问答':
            page=max(0,min(100000,int(request.get('page',0))))
            hits=db.execute(sql+' LIMIT 41 OFFSET ?',args+[page*40]).fetchall()
            results=[dict(id=k,name=names[k],t=t,kind=tag,text=excerpt(text,topic)) for k,t,tag,text,_ in hits[:40] if k in names]
            if kinds:results.sort(key=lambda x:(x['name'],x['t']))
            return dict(action=action,rows=results,more=len(hits)>40,engine='本地索引')
        query=clean(topic)
        if not query:raise ValueError('请输入要查找的内容')
        keys=set(digest.tokens(topic))
        def candidates():
            for i,(k,t,tag,text,s) in enumerate(db.execute(sql,args)):
                if tag in ('视频','章节') or k not in names:continue
                lexical=max(float(query in s),sum(1 for x in keys if x in s)/max(len(keys),1))
                priority=.12 if tag not in ('课件','字幕') else 0
                yield lexical+priority,-i,lexical,(k,t,tag,excerpt(text,topic))
        pool=heapq.nlargest(100,candidates())
        unique={}
        for _,_,lex,r in pool:
            key=(r[0],int(r[1]),clean(r[3]))
            if key not in unique:unique[key]=(lex,r)
        choices=list(unique.values())[:64]
        engine='词项匹配'
        warning=''
        sim=np.zeros(len(choices))
        if choices and request.get('semantic',True):
            try:
                # No persistent inference workers. The session is freed after this question.
                model=Encoder()
                vec=model.vectors(['为这个句子生成表示以用于检索相关文章：'+q]+[r[3] for _,r in choices])
                sim=vec[1:]@vec[0]
                engine='BGE · 离线语义排序'
            except Exception:
                warning='语义组件不可用，本次使用词项匹配。'
        ranked=[]
        for (lex,(k,t,tag,text)),v in zip(choices,sim):
            if lex<.25 and v<.64:continue
            ranked.append((.48*lex+.52*float(v),dict(id=k,name=names[k],t=t,kind=tag,text=text,related=lex<.25)))
        rows=[]
        for score,x in sorted(ranked,key=lambda item:-item[0]):
            if any(x['id']==y['id'] and (abs(x['t']-y['t'])<.12 or x['text']==y['text']) for y in rows):continue
            rows.append(x)
            if len(rows)>=8:break
        return dict(action=action,rows=rows,more=False,engine=engine,warning=warning)

