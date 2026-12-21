"""No external network, user files or paid tokens required."""
import os, sys, json, threading, unittest, tempfile, shutil, time, sqlite3
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from contextlib import closing

class Service(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.records.append((self.path,self.headers.get('Authorization'),payload))
        if self.path.startswith('/redirect'):
            self.send_response(307);self.send_header('Location','/unwanted');self.end_headers();return
        if self.path.startswith('/failure'):
            self.send_error(401,'do-not-leak-test-key');return
        if self.path.startswith('/slow'):time.sleep(2)
        data=json.dumps(dict(choices=[dict(message=dict(content='用条件判断确认成绩是否合格。'),finish_reason='stop')])).encode()
        self.send_response(200);self.end_headers()
        try:self.wfile.write(data)
        except OSError:pass

class Connections(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        with patch.dict(os.environ,FRAMENOTE_DATA=cls.temp.name):
            import app
        cls.mod=app
        cls.oldroot=app.ROOT;cls.host=app.app.config.get('HOST')
        app.ROOT=Path(cls.temp.name)
        app.app.config['HOST']='localhost'
        cls.client=app.app.test_client()
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),Service)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
        cls.base=f'http://127.0.0.1:{cls.server.server_port}'
        cls.cfg=dict(kind='api',url=cls.base+'/v1/',model='demo',key='do-not-leak-test-key')
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close()
        cls.mod.ROOT=cls.oldroot;cls.mod.app.config['HOST']=cls.host
        cls.temp.cleanup()
    def send(self,path,data=None):
        return self.client.open('/'+path+'?key='+self.mod.TOKEN,method='GET' if data is None else 'POST',
                                json=data,headers={'X-FrameNote':'1'})
    def setUp(self):
        self.server.records=[]
        self.send('connect',{'kind':'local'})
    def tearDown(self):
        self.send('connect',{'kind':'local'})
    def test_offline_default_and_protected_settings(self):
        self.assertEqual(self.send('connect').status_code,200)
        self.assertEqual(self.send('connect').json['kind'],'local')
        self.assertEqual(self.client.get('/connect').status_code,403)
        self.assertEqual(self.server.records,[])
    def test_api_session_and_probe(self):
        result=self.send('connect/check',self.cfg)
        self.assertEqual(result.status_code,200)
        path,auth,p=self.server.records.pop()
        self.assertEqual((path,auth,p['model']),('/v1/chat/completions','Bearer do-not-leak-test-key','demo'))
        self.assertEqual(self.send('connect').json['kind'],'local')
        result=self.send('connect',self.cfg)
        self.assertEqual(result.status_code,200)
        self.assertNotIn('do-not-leak',str(result.json)+str(self.send('connect').json))
        self.assertEqual(self.send('connect',dict(self.cfg,key='',url='https://changed.invalid/v1')).status_code,400)
        self.assertFalse(self.server.records)
    def test_bad_urls(self):
        for url in ('http://example.com','https://a:b@test.invalid','https://a.b/?q=private','file:///tmp/demo','https://good.invalid\\@bad.invalid'):
            self.assertEqual(self.send('connect',dict(self.cfg,url=url)).status_code,400,url)
    def test_no_redirect_or_disclosure(self):
        for path in ('redirect','failure'):
            r=self.send('connect/check',dict(self.cfg,url=self.base+'/'+path))
            self.assertEqual(r.status_code,400)
            self.assertNotIn(self.cfg['key'],str(r.json))
        self.assertEqual(len(self.server.records),2)
    def test_per_provider_drafts_and_preview_guard(self):
        import generation as g, digest
        a=self.mod;k='a'*32
        d=dict(id=k,mode='lesson',source='字幕',name='private-file.mp4',duration=60,rows=[],cues=[
            dict(start=0,end=12,text='第一句讲解只允许发送这个条件表达式。'),
            dict(start=24,end=44,text='另一部分的保密内容不应发送。')])
        digest.build(d);a.save(k,d)
        selection={'range':[0,13],'provider':'api'}
        self.assertEqual(self.send('connect',self.cfg).status_code,200)
        self.assertEqual(self.send('summarize/'+k,selection).status_code,400)
        preview=self.send('connect/preview/'+k,selection).json
        self.assertIn('第一句',preview['text'])
        self.assertNotIn('保密',preview['text'])
        self.assertFalse(self.server.records)
        self.assertEqual(self.send('summarize/'+k,dict(selection,approval='expired')).status_code,400)
        job=self.send('summarize/'+k,dict(selection,approval=preview['approval'])).json['id']
        for _ in range(100):
            status=self.send('status/'+job).json
            if status['percent'] in (100,-1):break
            time.sleep(.05)
        self.assertEqual(status['percent'],100,status)
        self.assertEqual(len(self.server.records),1)
        sent=str(self.server.records[0][2])
        self.assertIn('第一句',sent);self.assertNotIn('private-file',sent);self.assertNotIn('保密',sent)
        r=self.send('writer/'+k).json['ranges'][0]
        self.assertIn('合格',r['text'])
        self.assertEqual(r['provider'],'api')
        self.assertEqual(self.send('review/'+k,dict(revision=r['revision'],scope=r['scope'],action='edit',text='已核对')).status_code,200)
        self.send('connect',dict(kind='local'))
        self.assertFalse(self.send('writer/'+k).json['ranges'])
        self.send('connect',self.cfg)
        self.assertEqual(self.send('writer/'+k).json['ranges'][0]['text'],'已核对')
        self.assertNotIn(self.cfg['key'].encode(),(a.ROOT/'library.db').read_bytes())
    def test_cancel_network(self):
        self.assertEqual(self.send('connect',self.cfg).status_code,200)
        import providers
        stop=threading.Event()
        timer=threading.Timer(.15,stop.set);timer.start()
        begin=time.monotonic()
        with self.assertRaises(InterruptedError):
            providers.chat(providers.configure(dict(self.cfg,url=self.base+'/slow')), '测试',stop)
        self.assertLess(time.monotonic()-begin,1.5)
    def test_dsh_framing_permissions_and_text(self):
        self.assertEqual(self.send('connect').status_code,200)
        import providers
        runner=Path(self.temp.name)/'fake.py'
        runner.write_text('''import sys,json
def send(**x):print(json.dumps(dict(jsonrpc="2.0",**x)),flush=True)
for line in sys.stdin:
 x=json.loads(line);n=x.get('method');i=x['id']
 if n=='initialize':send(id=i,result=dict(protocolVersion=1,agentInfo={'name':'deepseek-harness-acp'}))
 elif n=='session/new':
  assert x['params']['mcpServers']==[]
  send(id=i,result=dict(sessionId='s'))
 elif n=='session/prompt':
  assert '测试文本' in x['params']['prompt'][0]['text']
  send(id=99,method='session/request_permission',params={'sessionId':'s'})
  reply=json.loads(sys.stdin.readline())
  assert reply['result']['outcome']['outcome']=='cancelled'
  for kind,s in [('agent_thought_chunk','hidden'),('agent_message_chunk','第一'),('agent_message_chunk','段')]:
   send(method='session/update',params={'sessionId':'s','update':{'sessionUpdate':kind,'content':{'type':'text','text':s}}})
  send(id=i,result=dict(stopReason='end_turn'))
 elif n=='session/close':break
''',encoding='utf8')
        with patch.object(providers,'detect',return_value=([sys.executable,'-X','utf8',str(runner)],False)):
            self.assertEqual(providers.acp('测试文本',threading.Event()),'第一段')

    def test_long_meeting_excludes_private_data_and_rejects_stale_confirmation(self):
        import digest
        a=self.mod;k='b'*32
        d=dict(id=k,mode='meeting',name='private.mp4',duration=700,source='字幕',rows=[],
               cues=[dict(start=i*2,end=i*2+1,text=f'测试步骤第{i}次，说明每一项的原因。小王周五之前提交报告。正式发布时间没有确定。') for i in range(260)])
        digest.build(d);a.save(k,d)
        self.send('connect',self.cfg)
        data={'section':-1,'provider':'api'}
        preview=self.send('connect/preview/'+k,data).json
        self.assertGreater(preview['count'],2)
        d['cues'][0]['text']='已修改的第一句话，请保留期限。'
        a.save(k,d)
        self.assertEqual(self.send('summarize/'+k,dict(data,approval=preview['approval'])).status_code,400)
        self.assertEqual(self.server.records,[])
        preview=self.send('connect/preview/'+k,data).json
        token=self.send('summarize/'+k,dict(data,approval=preview['approval'])).json['id']
        for _ in range(100):
            status=self.send('status/'+token).json
            if status['percent'] in (100,-1):break
            time.sleep(.05)
        self.assertEqual(status['percent'],100,status)
        self.assertEqual(len(self.server.records),preview['count'])
        self.assertIn('会议纪要',str(self.server.records[-1][2]))
        self.assertNotIn('private.mp4',str(self.server.records))
        self.assertIn('合格',self.send('writer/'+k).json['saved']['-1']['text'])
    def test_external_channel_is_explicit_in_progress(self):
        import digest
        k='c'*32
        d=dict(id=k,mode='lesson',name='test',duration=20,source='字幕',rows=[],
               cues=[dict(start=0,end=15,text='测试本机回环服务生成总结期间的状态显示。')])
        digest.build(d);self.mod.save(k,d)
        self.send('connect',dict(self.cfg,url=self.base+'/slow'))
        data={'section':-1,'provider':'api'}
        preview=self.send('connect/preview/'+k,data).json
        token=self.send('summarize/'+k,dict(data,approval=preview['approval'])).json['id']
        try:
            self.assertEqual(self.send('status/'+token).json.get('provider'),'api')
        finally:
            self.send('cancel/'+token,{})
            for _ in range(100):
                if self.send('status/'+token).json['percent']<0:break
                time.sleep(.02)
        self.assertNotIn('-1',self.send('writer/'+k).json['saved'])
