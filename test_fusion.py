"""Boundary, source independence and sentence-quality regression cases."""
import unittest
import digest,fusion

class Fusion(unittest.TestCase):
    def match(self,primary='主件约束',page='主键约束',heard='主键约束',src='内嵌字幕',t=1):
        d=dict(duration=30,rows=[dict(start=0,end=10,text=page),dict(start=10,end=30,text='无关的内容')],
               voice=[[0,1],[2,3]],captionOrigin=src,voiceCheck=[dict(start=t,end=t+3,text=heard)])
        c=dict(start=1,end=4,text=primary,origin=src)
        stats=fusion.attach(d,[c])
        self.assertEqual(c['text'],primary)
        return c['fusion'],stats

    def test_two_independent_matches(self):
        f,stats=self.match('主件约束。','请看：主 键 约 束','接下来讲主键约束')
        self.assertEqual(f['proposal'],'主键约束。')
        self.assertEqual(f['spoken'],1)
        self.assertEqual(stats['consensus'],1)

    def test_never_double_count(self):
        f,stats=self.match(src='画面字幕')
        self.assertFalse(f['proposal'])
        self.assertNotIn('consensus',stats)
        f,stats=self.match(src='本地听写')
        self.assertFalse(f['audio'])
        self.assertFalse(f['proposal'])

    def test_outside_window_and_conflict(self):
        f,_=self.match(t=4)
        self.assertFalse(f['proposal'])
        self.assertEqual(f['audio'],'')
        f,_=self.match(heard='主建约束')
        self.assertEqual(f['decision'],'来源冲突')
        self.assertFalse(f['proposal'])
        self.assertEqual(self.match(heard='主件约束')[0]['decision'],'原文有佐证')
        self.assertEqual(self.match('主键约束')[0]['decision'],'文字一致')

    def test_single_short_difference_is_not_a_vote(self):
        f,stats=self.match(heard='')
        self.assertEqual(f['decision'],'缺少可比文字')
        self.assertNotIn('different',stats)
    def test_sensitive_and_ambiguous(self):
        for src,dst in [('预算100元','预算200元'),('不能采用此方案','只能采用此方案'),('这是版本v1','这是版本v2')]:
            self.assertFalse(self.match(src,dst,dst)[0]['proposal'])
        self.assertFalse(fusion.match('主件约束','主键约束主建约束'))
        self.assertFalse(fusion.match('主键','外键'))

class Segmentation(unittest.TestCase):
    def visible(self,text,**kw):
        return digest.visible(dict(mode='meeting',cues=[dict(start=0,end=10,text=text,**kw)],rows=[]))
    def test_tasks(self):
        result=self.visible('小李负责前端小王负责测试')
        self.assertEqual([c['text'] for c in result],['小李负责前端。','小王负责测试'])
        self.assertEqual(result[0]['end'],result[1]['start'])
        self.assertTrue(digest.paragraph_break(dict(end=5),dict(t=5,text='小王负责测试'),'小李负责前端。'))
    def test_pause(self):
        text='第一轮已经顺利完成我们准备开始验收'
        self.assertEqual(len(self.visible(text)),1)
        self.assertEqual(self.visible(text,clock=[[8,3],[9,4]])[0]['end'],4)
        self.assertEqual(len(self.visible('我们要讨论的是如何处理异常数据',clock=[[6,3],[7,4]])),1)
    def test_manual(self):
        text='嗯，第一部分结束。接下来我们继续讲解。'
        self.assertEqual([x['text'] for x in self.visible(text,fixed=True)],[text])
    def test_transition(self):
        self.assertEqual(len(self.visible('这节课我们讨论约束接下来我们讨论主键问题')),2)
        self.assertTrue(digest.continues('数据不能。','包含重复记录。',.15))
        self.assertFalse(digest.continues('数据不能。','包含重复记录。',2))

class ImportChecks(unittest.TestCase):
    def test_remux_and_fallback(self):
        from pathlib import Path
        import engine,tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            original=engine.HERE/'lesson.mp4'
            fast=tmp/'fast.mp4'
            self.assertEqual(engine.transcode(original,fast),'直接封装')
            self.assertTrue(engine.probe(fast)[1])
            raw=tmp/'raw.mp4'
            engine.run('-i',original,'-t','2','-c:v','mpeg4','-an',raw)
            converted=tmp/'converted.mp4'
            self.assertEqual(engine.transcode(raw,converted),'重新编码')
            length,sound=engine.probe(converted)
            self.assertFalse(sound)
            self.assertAlmostEqual(length,2,delta=.2)

if __name__=='__main__':unittest.main()
