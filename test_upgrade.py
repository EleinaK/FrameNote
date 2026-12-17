"""Regression checks for selective gap filling, local frame changes and meeting edits."""
from pathlib import Path
import tempfile,unittest
import numpy as np
from PIL import Image,ImageDraw
import engine,speech,digest

def cue(a,b):
    return dict(start=a,end=b)

class GapChecks(unittest.TestCase):
    def test_length_and_voice(self):
        existing=[cue(4,6),cue(16,18),cue(28,30),cue(40,42)]
        voice=[[0,4],[19,21],[31,33],[36,38],[51,60]]
        report=speech.assess_gaps(existing,100,voice)
        self.assertEqual([r['reason'] for r in report],
            ['短间隔','语音不足','语音不足','疑似漏字幕','疑似漏字幕'])
        self.assertEqual([r['required'] for r in report],[3,3.5,3.5,3.5,8])
        self.assertEqual(speech.assess_gaps(existing,100,voice,4)[0]['reason'],'疑似漏字幕')
        self.assertEqual(speech.assess_gaps(existing,100,voice,20)[3]['reason'],'短间隔')

    def test_threshold_and_clipping(self):
        existing=[cue(0,1),cue(0,2),cue(8,10)]
        report=speech.assess_gaps(existing,10,[[1,4],[7,9]])
        self.assertEqual(len(report),1)
        self.assertEqual((report[0]['spoken'],report[0]['reason']),(3,'疑似漏字幕'))
        self.assertEqual(list(speech.gaps(1,9,speech.union(existing))),[(2,8)])
        self.assertEqual(speech.assess_gaps([cue(0,10)],10,[[1,4]]),[])

class FrameChecks(unittest.TestCase):
    def test_persistent_changes(self):
        a=np.zeros((216,384),dtype=float)
        b=a.copy()
        b[30:38,70:80]=255
        self.assertEqual(engine.block_change(a,b,b,True),0)
        b[30:43,70:140]=255
        self.assertGreater(engine.block_change(a,b,b,True),.075)
        self.assertEqual(engine.block_change(a,b,a,True),0)
        b=a.copy()
        b[180:195,70:240]=255
        self.assertEqual(engine.block_change(a,b,b,True),0)

    def test_local_only_in_selected_area(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            im=Image.new('RGB',(768,432),'white')
            im.save(root/'0.png')
            ImageDraw.Draw(im).rectangle((180,140,340,158),fill='black')
            im.save(root/'1.png')
            engine.run('-framerate','1/3','-i',root/'%d.png','-r','12','-pix_fmt','yuv420p',root/'video.mp4')
            def cuts(**options):
                return engine.analyse(root,dict(engine.DEFAULT,ocr=False,**options))['rows']
            self.assertEqual(len(cuts(local=False)),1)
            self.assertEqual([r['reason'] for r in cuts(local=True)],['首帧','局部变化'])
            box='0.15,0.20,0.55,0.52'
            self.assertEqual(len(cuts(areaMode='ignore',areaBox=box)),1)
            self.assertEqual(len(cuts(areaMode='focus',areaBox=box)),2)

class MeetingChecks(unittest.TestCase):
    def test_corrected_task(self):
        c=dict(start=0,end=5,text='小王负责周五前提交报告',uid='stable')
        d=dict(mode='meeting',duration=12,rows=[],cues=[c])
        digest.build(d)
        task=next(x for x in digest.board(d) if x['kind']=='待办')
        digest.annotate(d,dict(task,checked=True,done=True,due='周五下午'))
        c.update(text='小王负责周五前提交测试报告',start=.4,fixed=True)
        digest.build(d)
        task=next(x for x in digest.board(d) if x['kind']=='待办')
        self.assertIn('测试报告',task['text'])
        self.assertEqual((task['checked'],task['done'],task['due']),(True,True,'周五下午'))

if __name__=='__main__':
    unittest.main()
