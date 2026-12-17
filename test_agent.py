"""Local search, data isolation, resource limits and readable study output."""
import sqlite3,unittest,json,tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import local_agent as agent,study,digest
from engine import budget,workers

def record(text,name='声音课',mode='lesson'):
    data=dict(name=name,mode=mode,duration=15,rows=[dict(file='001.jpg',t=.5,start=0,end=15,text='屏幕文字',note='课后问题',keep=True)],
        cues=[dict(start=1,end=4,text=text),dict(start=7,end=10,text='请在课后比较波形的区别。')])
    digest.build(data)
    return data

class Search(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'library.db'
        self.one='1'*32
        self.two='2'*32
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('CREATE TABLE library(id TEXT PRIMARY KEY, data TEXT)')
            agent.setup(db)
        self.put(self.one,record('振幅越大，通常听到的声音就越响。'))
        self.put(self.two,record('小王负责周五前提交报告。','产品例会','meeting'))

    def put(self,k,d):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('INSERT OR REPLACE INTO library VALUES (?,?)',(k,json.dumps(d)))
    def load(self,k):
        with closing(sqlite3.connect(self.path)) as db:
            return json.loads(db.execute('select data from library where id=?',(k,)).fetchone()[0])
    def query(self,q,**opts):
        return agent.respond(self.path,self.load,dict(q=q,**opts))
    def test_sources_and_scope(self):
        self.assertEqual({r['id'] for r in self.query('课后问题')['rows']},{self.one,self.two})
        self.assertEqual(self.query('提交',id=self.one)['rows'],[])
        for q,kind in [('振幅 声音','字幕'),('课后问题','手记'),('屏幕文字','课件'),('第1章','章节'),('振幅','笔记')]:
            self.assertIn(kind,[r['kind'] for r in self.query(q,id=self.one)['rows']])
    def test_no_stale_edits(self):
        self.assertTrue(self.query('声音就越响')['rows'])
        self.put(self.one,record('第一个概念叫做频率。'))
        self.assertFalse(self.query('声音就越响')['rows'])
        self.assertTrue(self.query('频率')['rows'])
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("delete from library where id=?",(self.one,))
        self.assertFalse(self.query('频率')['rows'])
    def test_task_owner(self):
        r=self.query('小王有哪些任务？',mode='ask')['rows']
        self.assertTrue(r)
        self.assertEqual((r[0]['id'],r[0]['t'],r[0]['kind']),(self.two,1,'待办'))
        self.assertEqual(self.query('小李有哪些任务？',mode='ask')['rows'],[])
    def test_missing_model(self):
        with patch.object(agent,'Encoder',side_effect=OSError('missing')):
            answer=self.query('什么是振幅？',mode='ask')
            self.assertTrue(answer['warning'])
            self.assertTrue(answer['rows'])
            self.assertFalse(self.query('恒星光谱分类',mode='ask',semantic=False)['rows'])
    def test_model(self):
        answer=self.query('声音大小和什么有关？',mode='ask',id=self.one)
        self.assertIn('BGE',answer['engine'])
        self.assertIn('振幅',answer['rows'][0]['text'])
    def test_limit(self):
        self.assertEqual(workers(),2)
        self.assertLessEqual(len(agent.Encoder().tokens('无限测试'*200)),96)
        with self.assertRaises(ValueError):self.query('abc'*50)
        with self.assertRaises(ValueError):self.query('***',id='../')
    def test_summary(self):
        d=record('振幅越大，通常听到的声音就越响。')
        guide=study.build(d,digest.visible(d),[])
        self.assertEqual(guide['sections'][0]['notes'][0]['frame'],'001.jpg')
        self.assertTrue(guide['summary'])
        self.assertFalse(any('下一课' in n['text'] for n in self.query('主要讲了什么',mode='ask')['rows']))
        self.assertEqual(study.label('例如，创建一个表。'),'例子')
        self.assertEqual(study.label('下列说法正确的是A。'),'练习')

if __name__=='__main__':unittest.main()
