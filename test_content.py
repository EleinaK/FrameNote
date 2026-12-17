import unittest
import speech,digest

class Local(unittest.TestCase):
    def test_clean(self):
        for t in ('嗯嗯。','呃，那个，','嗯，啊，呃。','就是说，那个，嗯'):
            self.assertEqual(digest.polish(t),'')
        for t in ('这个方法可以用。','那个时候，额度不足。','然后提交报告。','不要删除。','好。','啊拉伯语'):
            self.assertEqual(digest.polish(t),t)
        self.assertEqual(digest.polish('嗯，那个，我们我们研究矩阵。'),'我们研究矩阵。')

    def test_topics(self):
        cues=[dict(start=t,end=t+3,text=s) for t,s in [
            (0,'嗯，那个，'),(4,'大家好。'),(8,'今天我们学习矩阵乘法。'),
            (12,'矩阵乘法要求行列匹配。'),(17,'接下来我们讨论向量内积。'),
            (21,'向量内积的结果是一个标量。')]]
        d=dict(mode='lesson',duration=26,rows=[],cues=cues)
        digest.build(d)
        self.assertEqual([c['title'] for c in d['chapters']],['第 1 章','第 2 章'])
        self.assertEqual(d['chapters'][1]['t'],17)
        self.assertEqual(digest.visible(d)[0]['idx'],1)
        self.assertIn('嗯',d['cues'][0]['text'])
        d['clean']=False
        digest.build(d,[dict(t=0,title='我的标题')])
        self.assertEqual(d['chapters'][0]['title'],'我的标题')
        self.assertEqual(len(digest.visible(d)),len(cues))
    def test_lecture(self):
        text=['好，同学们，这节课呢我们再来讲解一下数据结构。','栈采用后进先出策略。好，我们再来看队列。','队列采用先进先出策略。','队列的内容已经讲完。我们再来学习二叉树。','根节点可以有左右子树。']
        d=dict(mode='lesson',duration=92,rows=[],cues=[dict(start=i*18,end=i*18+17,text=s) for i,s in enumerate(text)])
        digest.build(d)
        self.assertEqual([x['title'] for x in d['chapters']],['第 1 章','第 2 章','第 3 章'])
        self.assertEqual(d['cues'][0]['text'],text[0])
        d['cues'][0]['text']='主件约束与外件约束'
        self.assertIn('主件',digest.visible(d)[0]['text'])
        d['cues'][1]['text']='数据库中不允许空值'
        self.assertIn('主键约束与外键约束',digest.visible(d)[0]['text'])
        d['clean']=False
        self.assertIn('主件',digest.visible(d)[0]['text'])

    def test_sentences(self):
        d=dict(mode='lesson',rows=[],duration=30,cues=[
            dict(start=0,end=6,text='这条数据将无法。'),
            dict(start=6.2,end=10,text='添加到表当中。'),
            dict(start=11,end=21,text='主键不能重复。接下来我们讨论外键。',clock=[[7,4.1]]),
            dict(start=22,end=27,text='例如订单编号。')])
        digest.build(d)
        v=digest.visible(d)
        self.assertEqual(v[0]['text'],'这条数据将无法添加到表当中。')
        self.assertEqual(v[0]['lastIdx'],1)
        self.assertEqual(v[2]['start'],15.1)
        self.assertEqual(v[1]['end'],v[2]['start'])
        self.assertTrue(all(x['start']<x['end']<=y['start'] for x,y in zip(v,v[1:])))
        self.assertEqual(digest.visible(dict(d,clean=False))[0]['text'],'这条数据将无法。')
        d['custom']=True
        digest.build(d,[dict(t=0,title='一'),dict(t=6.2,title='二')])
        self.assertEqual(digest.visible(d)[0]['lastIdx'],0)

    def test_boundaries(self):
        d=dict(mode='meeting',rows=[],duration=12,cues=[
            dict(start=0,end=6,text='小王负责整理。小李负责跟进。'),
            dict(start=6.2,end=10,text='版本为 2.5，数值为3.14。')])
        self.assertEqual([x['text'] for x in digest.visible(d)],['小王负责整理。','小李负责跟进。','版本为 2.5，数值为3.14。'])
        self.assertFalse(digest.continues('这件事需要。','小王负责确认',.1))
        self.assertFalse(digest.continues('任务将无法。','添加到表中。',3))
        self.assertFalse(digest.paragraph_break(dict(end=3),dict(t=3.1,text='这是答案。'),'什么是主键？'))
        self.assertTrue(digest.paragraph_break(dict(end=3),dict(t=3.1,text='给大家举个例子。'),'一个表中不允许有重复值。'))

    def test_single_caption(self):
        import copy
        cues=[dict(start=a,end=b,text=t) for a,b,t in [
            (0,10,'第一句。'),(1,3,'第二句。'),(1,4,'第二句。'),(1,5,'第三句。'),(6,9,'第四句。')]]
        original=copy.deepcopy(cues)
        for clean in (False,True):
            v=digest.visible(dict(cues=cues,clean=clean,rows=[],mode='lesson'))
            self.assertEqual([(c['start'],c['end']) for c in v],[(0,1),(1,3),(3,5),(6,9)])
            for t in [0,.999,1,2,3,4,5,5.9,6,9]:
                self.assertLessEqual(sum(c['start']<=t<c['end'] for c in v),1)
            self.assertEqual(cues,original)
            for fmt in ('srt','vtt'):
                exported=speech.parse(speech.subs(v,fmt).encode(),10)
                self.assertTrue(all(x['end']<=y['start'] for x,y in zip(exported,exported[1:])))

    def test_formats(self):
        data=[dict(start=0.123,end=2.001,text='A < B & C'),dict(start=3661.01,end=3670.99,text='复现')]
        for kind in ('srt','vtt'):
            self.assertEqual(data,speech.parse(speech.subs(data,kind).encode(),3700))
        with self.assertRaises(ValueError): speech.parse(b'invalid',3)
        self.assertEqual(speech.parse(b'WEBVTT\n\n00:01.000 --> 00:03.200\nhello',2)[0]['end'],2)
    def test_alignment(self):
        d=dict(rows=[{'start':0,'text':'甲'},{'start':5,'text':'乙'}],mode='meeting',duration=12,
               cues=[dict(start=0,end=5,text='正式发布时间还没有确定'),dict(start=5,end=10,text='小李负责测试')])
        digest.build(d)
        self.assertEqual(d['rows'][1]['speech'],'小李负责测试')
        self.assertEqual(set(d['groups']),{'待确认','待办'})
        self.assertEqual(digest.classify('如果决定采用新版'),'讨论')
        self.assertTrue(digest.compare('海样率决定了每秒记录多少个声音样本。','采样与还原采样率决定了每秒记录多少个声音样本。'))
        self.assertFalse(digest.compare('无从判断','无从判断'))
        d['cues']=[]
        digest.build(d)
        self.assertEqual(d['points'][0]['source'],'OCR')
    def test_modes(self):
        d=dict(name='示例',mode='lesson',duration=12,rows=[dict(start=0,text='')],
               cues=[dict(start=0,end=5,text='小王负责周五前提交报告'),dict(start=5,end=10,text='请大家课后完成练习')])
        digest.build(d)
        self.assertIn('第 1 章',digest.outline(d))
        self.assertNotIn('待复习',digest.outline(d))
        self.assertEqual(digest.board(d),[])
        d['mode']='meeting'
        digest.build(d)
        task=next(x for x in digest.board(d) if x['kind']=='待办')
        self.assertEqual((task['owner'],task['due'],task['done']),('小王','周五前',False))
        digest.annotate(d,dict(task,checked=True,due='周五下午'))
        self.assertIn('已核对',digest.outline(d))
        self.assertIn('周五下午',digest.outline(d))
        d['mode']='lesson'
        digest.build(d)
        self.assertEqual(digest.board(d),[])
        self.assertNotIn('周五下午',digest.outline(d))
        self.assertEqual(digest.fields('需要跟进'),('',''))
if __name__=='__main__':unittest.main()






