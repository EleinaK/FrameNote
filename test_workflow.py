from pathlib import Path
import sys
import os,subprocess,time,tempfile,json,sqlite3
from playwright.sync_api import sync_playwright
from engine import HERE,run
root=Path(sys.argv[2] if len(sys.argv)>2 else 'workflow_tests').resolve()
root.mkdir(exist_ok=True,parents=True)
with tempfile.TemporaryDirectory() as temp,sync_playwright() as pw:
 folder=Path(temp)
 argv=[str(Path(sys.argv[1]).resolve())] if len(sys.argv)>1 and sys.argv[1]!='source' else [sys.executable,str(HERE/'app.py')]
 proc=subprocess.Popen(argv+['--test'],env=dict(os.environ,FRAMENOTE_DATA=temp),creationflags=subprocess.CREATE_NO_WINDOW)
 for _ in range(600):
    if (folder/'test-url').exists():break
    time.sleep(.1)
 url=(folder/'test-url').read_text()
 browser=pw.chromium.launch(channel='msedge',headless=True)
 page=browser.new_page(viewport={'width':1440,'height':1000})
 page.set_default_timeout(60000)
 errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 def click(id):page.locator('#'+id).click()
 external=[]
 def route(r):
    if r.request.url.startswith(url.split('/?')[0]+'/'):r.continue_()
    else:external.append(r.request.url);r.abort()
 page.route('**/*',route)
 def idle():
    page.wait_for_selector('body:not(.busy)',timeout=90000)
    assert not errors,errors
    if page.is_visible('#msg'):raise Exception(page.inner_text('#msg'))
 def search(q,mode='literal'):
    click('lookup40');page.select_option('#intent40',mode)
    page.fill('#q40',q);click('go40')
    page.wait_for_selector('#go40:not(:disabled)')
    return page.inner_text('#answer40')
 try:
    page.goto(url);idle()
    click('try');idle()
    assert '课程概览' in page.inner_text('#entries')
    page.wait_for_selector('.unit40 img')
    page.wait_for_timeout(1400)
    page.screenshot(path=str(root/'overview40.png'))
    click('notes');page.locator('article textarea').first.fill('检查引用 <script>测试</script>')
    click('overview40')
    with page.expect_download() as save:click('guideExport')
    save.value.save_as(root/'study.html');idle()
    html=(root/'study.html').read_text('utf8')
    assert 'data:image/jpeg' in html and '&lt;script&gt;' in html and '<script>' not in html
    answer=search('声音大小和什么有关？','ask')
    print('ANSWER',answer[:250],page.inner_text('#hint40'),flush=True)
    assert '振幅' in answer and 'BGE' in page.inner_text('#hint40')
    page.screenshot(path=str(root/'answer40.png'))
    page.keyboard.press('Escape')
    click('addFile');click('meet');idle()
    assert '会议概览' in page.inner_text('#entries')
    answer=search('有哪些待办任务？','ask')
    assert '小王' in answer and '小李' in answer,answer
    page.keyboard.press('Escape')
    assert '手记' in search('检查引用')
    page.keyboard.press('Escape')
    hits=search('采样率')
    assert '声学入门' in hits and '课件' in hits,hits
    page.screenshot(path=str(root/'search40.png'))
    page.locator('.match40').filter(has_text='课件').first.click();idle()
    assert page.inner_text('#title')=='声学入门'
    assert page.locator('#video').evaluate('v=>v.currentTime')>=23
    page.set_viewport_size(dict(width=390,height=844));click('overview40')
    page.wait_for_timeout(400)
    page.screenshot(path=str(root/'narrow40.png'),full_page=True)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
    page.set_viewport_size(dict(width=1440,height=1000))
    bad=folder/'broken.mp4';bad.write_text('not a video')
    page.set_input_files('#file',[str(bad),str(HERE/'lesson.mp4'),str(HERE/'meeting.mp4')])
    page.wait_for_selector('#jobs40:not([hidden])')
    page.wait_for_timeout(1300)
    page.screenshot(path=str(root/'batch40.png'))
    idle()
    assert '2 / 3' in page.inner_text('#report40'),page.inner_text('#finished40')
    page.keyboard.press('Escape')
    page.set_input_files('#file',[str(HERE/'lesson.mp4'),str(HERE/'meeting.mp4')])
    page.wait_for_selector('#cancel:visible')
    click('stop40');idle()
    assert '未开始' in page.inner_text('#finished40')
    assert not errors and not external,(errors,external)
    print('PASS offline search and assistant, HTML export, playback, batch continuation and cancellation')
 finally:
    page.request.post(url.replace('/?','/quit?'),headers={'X-FrameNote':'1'},timeout=3000)
    browser.close()
    proc.wait(timeout=20)

