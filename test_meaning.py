import unittest,threading
from unittest.mock import patch
import stages,meaning
from relation_guard import Guard
from lesson_points import classify
class ReviewTests(unittest.TestCase):
    def test_contrast(self):
        for s,claim in [
            ('提交之前允许回滚','提交之后允许回滚'),
            ('每份文件至少需要3个副本','每份文件至多需要3个副本'),
            ('A组允许修改文件','A组禁止修改文件'),
            ('程序自动删除临时文件','程序手动删除临时文件'),
            ('温度升高时电阻变大','温度升高时电阻变小'),
            ('每秒采集48个样本','每秒采集24个样本'),
            ('PACK 用于压缩数据，OPEN 用于读取文件。','PACK 用于读取文件。')]:
            with self.subTest(s=s):
                value,why=meaning.assess(s,claim,.99)
                self.assertTrue(why)
                self.assertEqual(0,value)
    def test_directional_roles(self):
        for a,b in [('叶绿体把光能转化为化学能','叶绿体把化学能转化为光能'),('先测量身高，再记录体重。','先记录体重，再测量身高。'),('用路程除以时间','用时间除以路程')]:
            self.assertTrue(meaning.conflict(a,b))
    def test_optional_conditions(self):
        self.assertLess(meaning.assess('必须设置启动口令','设置启动口令',.97)[0],.41)
        self.assertGreaterEqual(meaning.assess('数据至少保存三天','数据保存不少于3天',.80)[0],.41)
    def test_quoted_evidence(self):
        rows=[dict(text='相机不支持实时录音。',t=0,end=9),dict(text='相机可以拍摄静态照片。',t=10,end=19)]
        g=Guard(rows,'相机',20)
        self.assertEqual('',g.check('相机不支持实时录音。')[0])
        a='相机支持实时录音。'
        why,x=g.check(a)
        self.assertTrue(why)
        self.assertEqual(g.replacements(a,why,x)[0]['raw'],rows[0]['text'])
        z=stages.review(stages.prepare('相机',rows,20),a,True,'相机',rows,20)
        self.assertNotIn(a,z['text'])
        self.assertEqual(z['claims'][0]['action'],'quote')
    def test_multiline_side(self):
        rows=[dict(t=0,end=3,text='左侧显示A组不匹配的项。'),dict(t=3,end=6,text='右侧显示B组的内容，'),dict(t=6,end=8,text='同时保留B组不匹配的项。')]
        g=Guard(rows,'试验',9)
        self.assertTrue(g.check('右侧显示A组不匹配的项。')[0])
        self.assertFalse(g.check('左侧显示A组不匹配的项。')[0])
    def test_fallback(self):
        with patch('local_agent.Encoder',side_effect=OSError('absent')):
            idx=meaning.Index([dict(s='测试')],['测试'])
            self.assertFalse(idx.ready)
            self.assertEqual(idx.cosine(0,0),0)
    def test_cancel(self):
        event=threading.Event();event.set()
        with self.assertRaises(InterruptedError):
            meaning.Index([dict(s='测试')],['测试'],event)
    def test_operation(self):
        self.assertEqual('操作',classify('点击文件菜单中的导出选项。'))
        r=[dict(t=i*10,end=i*10+8,text=s) for i,s in enumerate([
            '点击文件菜单，然后打开选项界面。','右键选择文件，然后点击导出按钮。','文件压缩是指减少文件占用空间的过程。','无损压缩必须保证数据能够完整恢复。'])]
        p=stages.prepare('文件导出操作',r,44,[0,20])
        self.assertIn('导出',p['material'])
    def test_cap(self):
        rows=[dict(t=i*10,end=i*10+8,text=s) for i,s in enumerate([
            '压力的单位是帕斯卡。','时间使用秒为单位。','电流的单位是安培。','位移的单位是米。'])]
        z=stages.review(stages.prepare('物理',rows,40,[0,10,20,30]),rows[0]['text'],True,'物理',rows,40)
        self.assertTrue(z['semantic'])
        self.assertLessEqual(len(z['reminders']),2)
        self.assertNotIn(1,[v['chapter'] for v in z['reminders']])
if __name__=='__main__':unittest.main()
