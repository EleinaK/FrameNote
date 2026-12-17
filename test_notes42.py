import unittest, threading, tempfile, sqlite3
from pathlib import Path
from unittest.mock import patch
import notes42 as nt, digest, generation as g

class Evidence(unittest.TestCase):
    def test_timed_ocr(self):
        rows=nt.material(dict(rows=[dict(start=3,end=8,text='PRIMARY KEY：唯一、非空'),dict(start=8,end=10,text='重复的演示文字',dup=1)]),
                         [dict(start=2,end=4,text='注意这一项的两个特点。')])
        self.assertEqual(nt.source(rows),'字幕 + 课件')
        self.assertEqual(len(rows),2)
        self.assertEqual(nt.select(rows,4,5),[(4,5,'PRIMARY KEY：唯一、非空','课件')])
    def test_noise(self):
        self.assertFalse(nt.screen_text('01 / 25',''))
        self.assertFalse(nt.screen_text('主键必须非空','主键必须非空。'))
        self.assertNotIn('许多',nt.screen_text('许多不相干的句子'*23+'（PRIMARY KEY）','声明主键'))
    def test_dedup(self):
        s='这些数据禁止重复。'
        self.assertEqual(nt.compact(s*4,'lesson',100),s)
        self.assertTrue(nt.checks('默认不允许空值。','允许空值。'))
    def test_condition(self):
        self.assertLess(digest.transition('只有满足温度条件，','才启动报警。',.8,True),0)
        self.assertGreater(digest.transition('已经完成。','接下来讨论下一批安排。',2,True),3)
        self.assertFalse(digest.paragraph_break(dict(text='如果温度过高，',end=5),dict(text='则停止实验。',t=6),'如果温度过高，'))
    def test_meeting(self):
        item=dict(t=1,kind='待办',source='字幕',text='确认测试',owner='小李',due='周三',done=False,checked=True)
        self.assertEqual(nt.blocks(dict(mode='meeting'),[],[item])[0]['entries'][0]['owner'],'小李')
    def test_cpu(self):
        with patch.object(g,'ram',return_value=1660):self.assertEqual(g.threads(),1)
    def test_quiz(self):
        self.assertEqual(nt.prepare([(0,2,'A. 该选项是错误的。','字幕')],'lesson'),'')
    def test_quiz_across_cues(self):
        chunk=[(i,i+1,x,'字幕') for i,x in enumerate(['如下对外键约束描述正确的是A不允许有重复，不允许有空值。','B不允许重复，允许有空值。','C允许有重复，不允许有空值D.','那么这四个答案当中哪个是正确的呢？','我们之前说过，外键允许有空值和重复值。'])]
        text=nt.prepare(chunk,'lesson')
        self.assertNotIn('不允许',text)
        self.assertIn('允许有空值和重复值',text)
    def test_range(self):
        for bad in [[1,1],[-1,2],[5,11],[float('nan'),7],[0,.2]]:
            with self.assertRaises(ValueError):g.scope_id(dict(duration=10),bad)

class Database(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'test.db'
        db=sqlite3.connect(self.path)
        with db:
            db.execute("CREATE TABLE library(id TEXT PRIMARY KEY,data TEXT)")
            db.execute("INSERT INTO library VALUES ('v','{}')")
            g.setup(db)
        db.close()
        self.d=dict(id='v',duration=50,mode='lesson',rows=[],chapters=[dict(t=0,end=25),dict(t=25,end=50)])
        self.c=[dict(start=i*5,end=i*5+5,text=('第%d个知识点。'%i)+'弹簧的长度发生变化，作用力也会随之改变。'*3) for i in range(10)]
        for name,value in (('verify',None),('ram',4000),('run',dict(text='弹簧长度变化时，作用力也会改变。',ended=True,peakMiB=1000))):
            obj=patch.object(g,name,return_value=value)
            setattr(self,name,obj.start());self.addCleanup(obj.stop)
    def get(self):return g.lookup(self.path,self.d,self.c)
    def generate(self,s=-1,force=False):
        return g.generate(self.path,self.d,self.c,s,threading.Event(),lambda *a:None,force)
    def test_interrupt(self):
        stop=threading.Event()
        def progress(p,msg,*a):
            if '已保存' in msg:stop.set()
        with self.assertRaises(InterruptedError):g.generate(self.path,self.d,self.c,-1,stop,progress)
        self.assertIn('0',self.get()['saved'])
        self.assertNotIn('-1',self.get()['saved'])
        self.assertEqual(self.generate()['reused'],1)
    def test_changed_one_chapter(self):
        self.generate()
        self.assertEqual(self.generate()['reused'],2)
        self.c[0]['text']='重新录制章节内容，第一项改为弹性势能。'
        self.assertIn('1',self.get()['saved'])
        self.assertEqual(self.generate()['reused'],1)
    def test_edit_protected(self):
        draft=self.generate()
        g.review(self.path,'v','-1','edit','人工稿',draft['revision'])
        with self.assertRaises(ValueError):g.review(self.path,'v','-1','edit','过期',draft['revision'])
        self.c[0]['text']='修改字幕后核对，保持手工版本。'
        self.assertTrue(self.get()['saved']['-1']['stale'])
        fresh=self.generate(force=True)
        self.assertEqual(fresh['text'],'人工稿')
        g.review(self.path,'v','-1','restore','',fresh['revision'])
        self.assertEqual(self.get()['saved']['-1']['text'],fresh['generated'])
    def test_range_keep(self):
        a=self.generate([1,7]);b=self.generate([6,10])
        self.assertEqual(len(self.get()['ranges']),2)
        self.assertEqual(a['parts'][0]['end'],7)
        g.review(self.path,'v',b['scope'],'remove','',b['revision'])
        self.assertEqual(len(self.get()['ranges']),1)
    def test_position_cleanup(self):
        db=sqlite3.connect(self.path)
        with db:
            db.execute("INSERT INTO resume42 VALUES ('v',18,23)")
            db.execute("DELETE FROM library")
            self.assertFalse(db.execute('SELECT * FROM resume42').fetchall())
        db.close()

