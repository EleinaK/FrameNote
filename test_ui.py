"""Windows integration test. Run with Python and Playwright installed."""
from pathlib import Path
import tempfile,subprocess,os,sys,time,json,zipfile
from playwright.sync_api import sync_playwright
def wait_page(page,expr,timeout=30000,arg=None):
    # Poll through the automation driver; page-side eval is disabled in production.
    deadline=time.monotonic()+timeout/1000
    while time.monotonic()<deadline:
        if page.evaluate(expr,arg):return
        page.wait_for_timeout(80)
    raise TimeoutError(expr)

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
    page.set_default_timeout(15000)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    def click(id): page.locator('#'+id).click()
    def scrub_test(track,video,playing=False,zoom=False):
        node=page.locator('#'+track)
        player=page.locator('#'+video)
        node.scroll_into_view_if_needed()
        box=node.bounding_box()
        def move(p):
            page.mouse.move(box['x']+box['width']*p,box['y']+box['height']*.5,steps=6)
        if playing:player.evaluate('async v=>{v.muted=true;await v.play()}')
        else:player.evaluate('v=>v.pause()')
        move(.25)
        page.mouse.down()
        left=page.inner_text('#left') if zoom else None
        move(.61)
        assert player.evaluate('v=>v.paused')
        assert page.locator('.seekTip:visible').count()==1
        if zoom:assert page.inner_text('#left')==left
        if track=='mini':page.screenshot(path=str(artifacts/'scrubbing.png'))
        t=player.evaluate('v=>v.currentTime')
        print('DRAG',track,t,playing)
        if not zoom:assert abs(t-24.43)<.35
        page.mouse.up()
        page.wait_for_timeout(300)
        assert player.evaluate('v=>v.paused')!=playing
        player.evaluate('v=>v.pause()')
        node.focus()
        page.keyboard.press('ArrowLeft')
        assert player.evaluate('v=>v.currentTime')<t
    def idle():
        page.wait_for_selector('body:not(.busy)',timeout=90000)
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
                click('library');page.locator('#history button').filter(has_text='产品发布').first.click();idle()
                assert page.inner_text('#title')=='产品发布'
                click('transcript')
                assert '提交' in page.inner_text('#entries')
                click('brief')
                assert '周五 17:00' in page.inner_text('#entries') and '已核对' in page.inner_text('#entries')
                print('PASS restart')
                break
            page.screenshot(path=str(artifacts/'home.png'))
            click('try')
            page.wait_for_selector('#pipeline .working')
            page.screenshot(path=str(artifacts/'progress.png'))
            idle()
            wait_page(page,"document.querySelector('video').readyState>=1")
            page.wait_for_timeout(1500)
            page.locator('#video').evaluate('v=>v.currentTime=1.2')
            page.wait_for_timeout(1200)
            print(page.inner_text('#warn'))
            click('transcript')
            print(page.inner_text('#entries'))
            assert page.locator('.cue').count()>=4
            assert '频率' in page.inner_text('#entries')
            page.screenshot(path=str(artifacts/'lesson.png'),full_page=True)
            assert page.inner_text('#title')=='声学入门'
            scrub_test('mini','video')
            click('labLaunch')
            wait_page(page,"document.querySelector('#preview').readyState>=2")
            page.wait_for_timeout(900)
            assert '首次分析耗时' in page.inner_text('#inspect')
            page.screenshot(path=str(artifacts/'overview.png'))
            scrub_test('tracks','preview',True)
            click('stage1')
            page.wait_for_timeout(1100)
            assert page.locator('#inspect .pair img').evaluate('e=>e.naturalWidth==384 && e.naturalHeight==72')
            print('SCENE',page.inner_text('#inspect'))
            assert '4 次切换' in page.inner_text('#inspect')
            page.screenshot(path=str(artifacts/'scene.png'))
            page.locator('#tryThreshold').fill('0.36')
            assert '4 次切换' in page.inner_text('#inspect')
            page.uncheck('#localPreview')
            assert '1 次切换' in page.inner_text('#inspect')
            page.select_option('#compareMethod','pixel')
            page.locator('#tryThreshold').fill('1')
            assert '0 次切换' in page.inner_text('#inspect')
            click('stage2')
            assert '音量窗口' in page.inner_text('#inspect')
            page.keyboard.press('ArrowRight')
            page.wait_for_timeout(900)
            print('ALIGN',page.inner_text('#inspect'))
            assert '课件对照' in page.inner_text('#inspect')
            page.screenshot(path=str(artifacts/'align.png'))
            click('stage4')
            assert '基础分' in page.inner_text('#inspect')
            page.wait_for_timeout(700)
            page.screenshot(path=str(artifacts/'ranking.png'))
            for w,h in [(1280,720),(390,844)]:
                page.set_viewport_size(dict(width=w,height=h))
                page.wait_for_timeout(200)
                page.screenshot(path=str(artifacts/f'lab{w}.png'))
                assert page.evaluate("document.querySelector('#lab').scrollWidth<=innerWidth")
            page.set_viewport_size(dict(width=1440,height=1050))
            click('stage5')
            assert '语音字幕覆盖率' in page.inner_text('#inspect')
            click('tour')
            page.wait_for_selector('#stage1[aria-current=true]',timeout=13000)
            wait_page(page,"document.querySelector('#caption').textContent.includes('自动试调')",timeout=7000)
            assert page.is_checked('#localPreview')
            assert '4 次切换' in page.inner_text('#inspect')
            click('tour')
            click('back')
            assert not errors,errors
            print('PASS analysis walkthrough')
            assert '第 3 章' in page.inner_text('#entries') and not page.is_visible('#brief')
            click('submore');click('full')
            assert '第 1 章' in page.inner_text('#entries')
            page.screenshot(path=str(artifacts/'reading.png'))
            click('transcript')
            page.fill('#find','频率')
            page.locator('.cue').first.click()
            wait_page(page,"document.querySelector('video').currentTime>=16")
            t=page.locator('#video').evaluate('async v=>{v.muted=true;await v.play();return v.currentTime}')
            wait_page(page,"t=>document.querySelector('video').currentTime>t+.18",arg=t)
            page.locator('#video').evaluate('v=>v.pause()')
            page.fill('#find','')
            for kind in ('srt','vtt','txt','outline'):
                click('share');page.select_option('#format',kind);fetch('download','lesson.'+kind)
                assert '频率' in (artifacts/('lesson.'+kind)).read_text('utf8') or kind=='outline'
            page.locator('.cue button').nth(3).click()
            page.fill('#words','采样率决定了每秒记录多少个声音样本。')
            click('apply');idle()
            assert '采样率' in page.inner_text('#entries')
            click('notes');assert '采样率' in page.locator('#cards').text_content()
            click('chap')
            page.locator('.cue button').first.click()
            page.fill('#words','第一章 · 声音原理')
            click('apply');idle()
            assert '第一章' in page.inner_text('#entries')
            page.locator('.cue button').first.click()
            page.fill('#words','')
            click('apply');idle()
            assert '第一章' not in page.inner_text('#entries')
            assert not page.is_visible('#brief') and '第 1 章' in page.inner_text('#entries')
            page.screenshot(path=str(artifacts/'course.png'))
            click('share');page.select_option('#format','outline');fetch('download','course.txt')
            click('more');click('changeMode');idle()
            assert '待核对' in page.inner_text('#entries')
            click('more');click('changeMode');idle()
            assert not page.is_visible('#brief') and '第 1 章' in page.inner_text('#entries')
            assert '待复习' not in (artifacts/'course.txt').read_text('utf8')
            click('notes')
            page.locator('article textarea').first.fill('测试笔记')
            page.wait_for_timeout(700);idle()
            for kind in ('md','pdf','json','jpg','zip'):
                click('share');page.select_option('#format',kind)
                fetch('download','lesson.'+('md.zip' if kind=='md' else kind))
            with zipfile.ZipFile(artifacts/'lesson.md.zip') as z:
                assert z.testzip()==None and '采样率' in z.read('notes.md').decode()
            click('transcript')
            page.on('dialog',lambda dialog:dialog.accept())
            overlap=artifacts/'overlap.vtt'
            overlap.write_text('WEBVTT\n\n00:00.000 --> 00:04.000\n第一句。\n\n00:02.000 --> 00:06.000\n第二句。\n\n00:02.000 --> 00:06.000\n第三句。\n','utf8')
            page.set_input_files('#subfile',str(overlap));idle()
            def one_caption(t,expected):
                state=page.locator('#video').evaluate("""async(v,t)=>{
                  v.pause();await new Promise(resolve=>{v.addEventListener('seeked',resolve,{once:true});v.currentTime=t})
                  await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))
                  return [v.currentTime,...Array.from(v.textTracks).flatMap(track=>Array.from(track.activeCues||[],c=>c.text))]
                }""",t)
                print('CAPTION',state)
                assert state[1:]==([expected] if expected else []),state
                assert page.locator('#entries .cue.active').count()==int(bool(expected))
            for t,expected in [(1.98,'第一句。'),(2,'第二句。'),(4,'第三句。'),(6,''),(2.25,'第二句。')]:
                one_caption(t,expected)
            click('submore');click('cleanToggle');idle()
            one_caption(4.5,'第三句。')
            click('submore');click('cleanToggle');idle()
            one_caption(2.5,'第二句。')
            click('share');page.select_option('#format','srt');fetch('download','overlap.srt')
            assert '00:00:00,000 --> 00:00:02,000' in (artifacts/'overlap.srt').read_text('utf8')
            noisy=artifacts/'noisy.vtt'
            noisy.write_text('WEBVTT\n\n00:00.000 --> 00:01.000\n嗯嗯，那个，\n\n00:02.000 --> 00:05.000\n呃，那个，这个方法可以用。\n','utf8')
            page.set_input_files('#subfile',str(noisy));idle()
            assert page.locator('.cue').count()==1 and '这个方法可以用。' in page.inner_text('#entries')
            click('submore');click('cleanToggle');idle()
            assert page.locator('.cue').count()==2 and '嗯嗯' in page.inner_text('#entries')
            click('submore');click('cleanToggle');idle()
            click('share');page.select_option('#format','srt');fetch('download','cleaned.srt')
            assert '呃' not in (artifacts/'cleaned.srt').read_text('utf8')
            page.set_input_files('#subfile',str(artifacts/'lesson.vtt'));idle()
            assert '频率' in page.inner_text('#entries')
            page.set_input_files('#file',str(base/'lesson.mp4'));idle()
            assert page.inner_text('#title')=='lesson.mp4'
            click('more');click('cfg')
            page.locator('#settings summary').click();page.uncheck('#ocr')
            click('again')
            page.wait_for_selector('#cancel')
            click('cancel')
            page.wait_for_selector('body:not(.busy)',timeout=90000)
            assert '已取消' in page.inner_text('#msg')
            print('PASS cancel')
            click('more');click('cfg')
            page.check('#ocr')
            page.locator('#settings button').first.click()
            click('addFile')
            click('meet');idle();click('brief')
            print('MEETING',page.inner_text('#entries'))
            assert all(x in page.inner_text('#entries') for x in ('负责','小王','决定','需要'))
            page.locator('.resultLine').filter(has_text='小王').locator('.resultEdit').first.click()
            page.fill('#due','周五 17:00');page.check('#checked');click('saveItem');idle()
            assert '周五 17:00' in page.inner_text('#entries')
            page.wait_for_timeout(1700)
            page.screenshot(path=str(artifacts/'meeting.png'))
            click('labLaunch');click('stage4')
            assert '小王' in page.inner_text('#inspect')
            click('back')
            click('share');page.select_option('#format','outline')
            fetch('download','meeting.txt')
            click('advanced')
            scrub_test('chart','video')
            click('plus')
            scrub_test('chart','video',False,True)
            click('cut');page.fill('#b','2');fetch('render','short.mp4')
            assert abs(probe(artifacts/'short.mp4')[0]-2)<.2
            click('more');click('theme');page.wait_for_timeout(300)
            page.screenshot(path=str(artifacts/'dark.png'))
            click('more');click('theme')
            click('library');page.locator('#history button').last.click();idle()
            click('add');idle()
            assert page.locator('article').count()==6
            for w,h in [(1280,720),(840,768),(390,844)]:
                page.set_viewport_size(dict(width=w,height=h))
                page.wait_for_timeout(300)
                page.screenshot(path=str(artifacts/f'notes{w}.png'),full_page=True)
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            click('library');page.locator('#history button').filter(has_text='产品发布').first.click();idle()
            assert not errors,errors
            print('PASS playback, ASR, edit, linked notes, chapters, export, import and meeting')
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











