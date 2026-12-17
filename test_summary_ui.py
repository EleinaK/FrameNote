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
    def wait_until(condition,timeout=15000):
        start=time.monotonic()
        while not page.evaluate(condition):
            if time.monotonic()-start>timeout or errors:raise Exception((condition,errors,page.inner_text('#message42'),page.evaluate('[media42,v.currentTime,d?.resume]')))
            page.wait_for_timeout(120)
    def done():
        wait_until("!running42",timeout=180000)
        idle()
        if page.is_visible('#background42'):raise Exception(page.inner_text('#message42'))
    page.evaluate('v.currentTime=8')
    page.wait_for_timeout(300)
    click('write41--1')
    page.wait_for_selector('#stop42:visible')
    assert page.evaluate("!$('workspace').inert")
    page.evaluate('v.play()')
    click('transcript')
    page.wait_for_timeout(550)
    assert page.evaluate('v.currentTime>8.1')
    page.evaluate('v.pause()')
    click('overview40')
    done()
    rootBox=page.locator('#draft41--1')
    original=rootBox.locator('p').first.inner_text()
    print('COURSE',original,flush=True)
    rootBox.locator('.structured42 summary').click()
    assert rootBox.locator('.structured42 strong').count()
    page.screenshot(path=str(root/'course42.png'))
    rootBox.locator('.sources42 summary').click()
    assert rootBox.locator('.source42').count()
    rootBox.locator('.source42').first.click()
    rootBox.locator('.edit42').click()
    edited='校订内容 <script>测试</script> 保留人工修改'
    page.fill('#draftText42',edited)
    click('saveReview42')
    page.wait_for_selector('#editDialog42',state='hidden')
    assert edited in rootBox.inner_text()
    rootBox.locator('.regen42').click()
    done()
    assert edited in rootBox.inner_text()
    rootBox.locator('.toggle42').click()
    wait_until("!d.writer.saved[-1].edited")
    assert edited not in rootBox.inner_text()
    rootBox.locator('.toggle42').click()
    wait_until("d.writer.saved[-1].edited")
    click('range42')
    page.fill('#from42','00:21');page.fill('#to42','00:08');click('submitRange42')
    assert page.inner_text('#rangeError42')
    page.fill('#from42','00:08');page.fill('#to42','00:24')
    assert not page.inner_text('#rangeError42')
    page.screenshot(path=str(root/'range42.png'))
    click('submitRange42');done()
    assert page.locator('#draft41-r-8000-24000').count()==1
    print('RANGE',page.evaluate("d.writer.ranges[0].text"),flush=True)
    assert page.evaluate("d.writer.ranges[0].parts.every(p=>p.start>=8&&p.end<=24)")
    page.evaluate("v.currentTime=16.25")
    wait_until("v.readyState>0 && !v.seeking")
    page.wait_for_timeout(400)
    page.reload();idle()
    wait_until("Math.abs(v.currentTime-16.25)<.15",timeout=10000)
    assert edited in rootBox.inner_text()
    # Restart the server against the same temporary database, with a new loopback port.
    page.goto('about:blank')
    page.request.post(url.replace('/?','/quit?'),headers={'X-FrameNote':'1'},timeout=4000)
    proc.wait(timeout=20)
    proc=subprocess.Popen(argv+['--test'],env=dict(os.environ,FRAMENOTE_DATA=temp),creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(600):
        next_url=(folder/'test-url').read_text()
        if next_url and next_url!=url:break
        time.sleep(.1)
    assert next_url and next_url!=url
    url=next_url
    page.goto(url);idle()
    wait_until("Math.abs(v.currentTime-16.25)<.15")
    print('PASS position after restart',page.evaluate('v.currentTime'),flush=True)
    assert edited in rootBox.inner_text()
    with page.expect_download() as save:click('guideExport')
    save.value.save_as(root/'draft42.html');idle()
    html=(root/'draft42.html').read_text('utf8')
    assert '片段总结' in html and '&lt;script&gt;' in html and '<script>' not in html
    page.evaluate("async()=>{d=await api('content/'+d.id,{chapters:[{t:0,title:''},{t:20,title:''}]});renderStudy()}")
    click('write41-0');done()
    assert page.is_visible('#draft41-0')
    page.evaluate("async()=>{d=await api('content/'+d.id,{cues:[{start:0,end:12,text:'核对今天例会材料，原定明天上线的测试方案暂时还没有通过。'}]});renderStudy()}")
    assert edited in rootBox.inner_text() and page.evaluate("d.writer.saved[-1].stale")
    rootBox.locator('.regen42').click()
    page.wait_for_selector('#stop42:visible')
    page.wait_for_timeout(300)
    click('stop42')
    wait_until("!running42")
    assert '取消' in page.inner_text('#message42'),page.inner_text('#message42')
    click('hide42');click('addFile');click('meet');idle()
    click('write41--1');done()
    print('MEETING',rootBox.inner_text(),flush=True)
    rootBox.locator('.structured42 summary').click()
    assert '行动清单' in rootBox.inner_text()
    page.screenshot(path=str(root/'meeting42.png'))
    page.set_viewport_size(dict(width=390,height=844))
    page.wait_for_timeout(400)
    page.screenshot(path=str(root/'narrow42.png'),full_page=True)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert not errors and not external,(errors,external)
    print('PASS playback during generation, structured notes, evidence, edit, restore, regenerate, range, resume, HTML, cancel, meeting, mobile, offline')
 finally:
    page.request.post(url.replace('/?','/quit?'),headers={'X-FrameNote':'1'},timeout=3000)
    browser.close()
    proc.wait(timeout=20)

