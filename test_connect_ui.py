"""Optional offline Edge scenario for either source or Windows build."""
from pathlib import Path
import os,sys,threading,subprocess,tempfile,time,shutil
from playwright.sync_api import sync_playwright,expect
from test_connect import Service, ThreadingHTTPServer

def exercise():
    root=Path(__file__).resolve().parent
    out=Path(sys.argv[2]).resolve();out.mkdir(exist_ok=True,parents=True)
    svc=ThreadingHTTPServer(('127.0.0.1',0),Service);svc.records=[]
    threading.Thread(target=svc.serve_forever,daemon=True).start()
    launch=[sys.executable,'-B',str(root/'app.py')] if sys.argv[1]=='source' else [str(Path(sys.argv[1]).resolve())]
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        work=Path(tmp)/'data';work.mkdir()
        if len(sys.argv)>3:shutil.copytree(sys.argv[3],work,dirs_exist_ok=True)
        env=dict(os.environ,FRAMENOTE_DATA=str(work),DSH_HOME=str(Path(tmp)/'dsh'))
        proc=subprocess.Popen(launch+['--test'],env=env,creationflags=subprocess.CREATE_NO_WINDOW)
        page=browser=None
        try:
            for _ in range(700):
                if (work/'test-url').exists():break
                if proc.poll() is not None:raise RuntimeError('App exited')
                time.sleep(.1)
            url=(work/'test-url').read_text()
            browser=pw.chromium.launch(channel='msedge',headless=True,args=['--disable-background-networking','--disable-sync','--disable-component-update','--no-first-run'])
            page=browser.new_page(viewport={'width':1380,'height':900})
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(url.split('/?')[0]+'/') else r.abort())
            page.set_default_timeout(25000)
            page.goto(url)
            b=lambda name:page.locator('#'+name)
            assert b('connectOpen').count()==1,'summary provider selector is missing'
            b('connectOpen').click()
            expect(b('providerKind')).to_have_value('local')
            b('providerKind').select_option('dsh')
            if page.locator('#providerKind option[value=dsh]').is_enabled():
                b('probeProvider').click();expect(b('providerStatus')).to_contain_text('握手成功',timeout=45000)
                print('DSH handshake passed',flush=True)
            b('providerKind').select_option('api')
            b('apiUrl').fill(f'http://127.0.0.1:{svc.server_port}/v1')
            b('apiModel').fill('local-test')
            b('apiSecret').fill('sample-sealed-key')
            page.screenshot(path=str(out/'settings.png'))
            b('probeProvider').click();expect(b('providerStatus')).to_contain_text('接口可用')
            assert len(svc.records)==1
            b('saveProvider').click();expect(b('connectPanel')).not_to_be_visible()
            assert not b('apiSecret').input_value()
            b('try').click()
            b('write41--1').click(timeout=110000)
            expect(b('sendPreview')).to_be_visible()
            text=b('sendBody').inner_text()
            assert '波形' in text and 'sample-sealed-key' not in text and '声学入门' not in text[:4]
            page.screenshot(path=str(out/'send.png'))
            b('denySend').click();expect(b('sendPreview')).not_to_be_visible()
            assert len(svc.records)==1
            b('write41--1').click();b('allowSend').click()
            expect(b('draft41--1')).to_contain_text('用条件判断确认成绩是否合格')
            assert len(svc.records)==2 and svc.records[1][1]=='Bearer sample-sealed-key'
            assert 'sample-sealed-key' not in page.content()
            page.screenshot(path=str(out/'result.png'))
            page.set_viewport_size({'width':390,'height':844})
            b('more').click();b('connectMenu').click()
            expect(b('connectPanel')).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.screenshot(path=str(out/'mobile.png'))
            b('providerKind').select_option('local');b('saveProvider').click()
            expect(b('write41--1')).to_be_visible()
            assert not errors,errors
            print('PASS API, preview, cancellation, generation, source switch, mobile',flush=True)
        finally:
            if page:
                try:page.request.post(url.replace('/?','/quit?'),headers={'X-FrameNote':'1'},timeout=3000)
                except Exception:pass
            if browser:browser.close()
            try:proc.wait(timeout=6)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
            svc.shutdown();svc.server_close()

if __name__=='__main__':exercise()
