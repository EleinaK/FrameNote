"""Windows integration test. Run with Python and Playwright installed."""
from pathlib import Path
import tempfile,subprocess,os,sys,time,json,zipfile
from playwright.sync_api import sync_playwright
from engine import probe
base=Path(__file__).resolve().parent
artifacts=Path(sys.argv[2] if len(sys.argv)>2 else 'test_results').resolve()
artifacts.mkdir(exist_ok=True,parents=True)
command=[str(Path(sys.argv[1]).resolve()),'--test'] if len(sys.argv)>1 and sys.argv[1]!='source' else [sys.executable,str(base/'app.py'),'--test']
def boot(tmp):
    f=tmp/'test-url'
    f.unlink(missing_ok=True)
    proc=subprocess.Popen(command,env=dict(os.environ,FRAMENOTE_DATA=str(tmp)),creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(600):
        if f.exists() and f.stat().st_size: return proc,f.read_text()
        if proc.poll()!=None: raise Exception('server exited')
        time.sleep(.1)
    raise TimeoutError
with tempfile.TemporaryDirectory() as td,sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1440,'height':1050},accept_downloads=True)
    page.set_default_timeout(30000)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    def click(id): page.locator('#'+id).click()
    def idle():
        page.wait_for_selector('body:not(.busy)')
        if page.is_visible('#msg'): raise Exception(page.inner_text('#msg'))
    def fetch(id,name):
        with page.expect_download(timeout=60000) as save: click(id)
        save.value.save_as(artifacts/name)
        idle()
    for i in range(2):
        proc,url=boot(Path(td))
        try:
            page.goto(url)
            idle()
            if i:
                page.select_option('#history',index=2)
                idle()
                assert page.locator('textarea').first.input_value()=='复现测试'
                print('PASS restart')
                break
            click('try')
            idle()
            page.wait_for_function("document.querySelector('video').readyState>=1")
            page.wait_for_function("Array.from(document.images).every(i=>i.complete)")
            page.screenshot(path=str(artifacts/'workspace.png'),full_page=True)
            print(page.inner_text('#summary'),page.inner_text('#warn'))
            assert page.locator('article').count()==6
            assert page.locator('article.selected').count()==5
            page.fill('#query','频率')
            assert page.locator('article').count()==1
            page.locator('article img').click()
            page.wait_for_function("document.querySelector('video').currentTime>=8")
            t=page.locator('video').evaluate('async v=>{v.muted=true;await v.play();return v.currentTime}')
            page.wait_for_function("t=>document.querySelector('video').currentTime>t+.18",arg=t)
            page.locator('video').evaluate('v=>v.pause()')
            print('PASS OCR, seek and playback')
            page.fill('#query','')
            page.locator('textarea').first.fill('复现测试')
            click('save');idle()
            for ext in ['jpg','zip','md','pdf','json']:
                page.select_option('#format',ext)
                path=artifacts/('result.'+ext)
                fetch('download',path.name)
                print(ext,path.stat().st_size)
                if ext in ('zip','md'):
                    with zipfile.ZipFile(path) as z:
                        assert z.testzip()==None and len(z.namelist())==(6 if ext=='md' else 5)
                if ext=='json':
                    data=json.loads(path.read_text('utf8'))
                    assert data['rows'][0]['note']=='复现测试'
                    print('elapsed',data['elapsed'])
                if ext=='pdf': assert path.read_bytes().count(b'/Type /Page')>=5
            click('cut')
            for start,end in [(1,3),(9,12)]:
                page.fill('#a',str(start));page.fill('#b',str(end));click('append')
            fetch('render','merged.mp4')
            length,_=probe(artifacts/'merged.mp4')
            print('merged',length)
            assert abs(length-5)<.2
            click('add');idle()
            assert page.locator('article').count()==7
            page.set_input_files('#file',str(base/'demo.mp4'))
            idle()
            assert page.inner_text('#title')=='demo.mp4'
            page.select_option('#history',index=2)
            idle()
            assert page.locator('article').count()==7
            click('save');idle()
            assert not errors,errors
            print('PASS export, import, edit and history')
        except Exception:
            print(errors,page.inner_text('body')[:500])
            page.screenshot(path=str(artifacts/'error.png'))
            raise
        finally:
            try: page.request.post(url.replace('/?','/quit?'),headers={'X-FrameNote':'1'},timeout=2000)
            except Exception: pass
            try: proc.wait(10)
            except subprocess.TimeoutExpired: proc.terminate()
    browser.close()

