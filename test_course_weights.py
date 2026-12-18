import unittest,tempfile,hashlib
from unittest.mock import patch
from pathlib import Path
import generation as g

class CourseWeights(unittest.TestCase):
    def test_hash_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'lesson.gguf'
            sha=hashlib.sha256(b'adapter').hexdigest()
            with patch.object(g,'ADAPTER',p),patch.object(g,'ACTIVE',(p,.55)),patch.object(g,'ADAPTER_HASH',sha):
                with self.assertRaises(ValueError):g.verify_weights()
                p.write_bytes(b'adapter')
                g.verify_weights()
                p.write_bytes(b'invalid')
                with self.assertRaises(ValueError):g.verify_weights()
    def test_archive_hash(self):
        if g.ADAPTER.is_file() and g.ACTIVE:
            g.verify_weights()
            self.assertGreater(g.STRENGTH,0)
            self.assertLessEqual(g.STRENGTH,1.)
        else:self.skipTest('optional Writer directory missing or --base selected')
    def test_only_whole_lesson(self):
        with patch.object(g.subprocess,'Popen') as popen,patch.object(g,'usage',return_value=(0,0)):
            proc=popen.return_value.__enter__.return_value
            proc.communicate.return_value=('内容。[end of text]'.encode(),b'')
            proc.returncode=0
            for mode,adapter,on in [('staged',(g.ADAPTER,.55),True),('staged',False,False),('lesson',(g.ADAPTER,.55),False),('meeting',(g.ADAPTER,.55),False)]:
                g.run(g.EXE,g.MODEL,'输入',mode,adapter=adapter)
                cmd=popen.call_args.args[0]
                self.assertIn('--offline',cmd)
                self.assertEqual(cmd[cmd.index('-ngl')+1],'0')
                self.assertEqual('--lora-scaled' in cmd,on)
                if on:self.assertEqual(cmd[cmd.index('--lora-scaled')+1],'lesson19.gguf:0.55')
    def test_model_affects_only_lecture_cache(self):
        d=dict(mode='lesson',duration=80,chapters=[dict(t=0,end=80)])
        def key(active,scope):
            with patch.object(g,'ACTIVE',active):
                return g.plan(d,([(0,5,'讲解样本','字幕')],[]),scope)['key']
        self.assertNotEqual(key(True,'-1'),key(False,'-1'))
        self.assertEqual(key(True,'r:0:80000'),key(False,'r:0:80000'))
        d['mode']='meeting'
        self.assertEqual(key(True,'-1'),key(False,'-1'))
    def test_disabled_with_bad_adapter(self):
        with patch.object(g,'ADAPTER',Path('absent.gguf')),patch.object(g,'ACTIVE',False):
            g.verify_weights()
if __name__=='__main__':unittest.main()
