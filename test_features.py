from pathlib import Path
import sys
import os,subprocess,time,tempfile,json,sqlite3
from playwright.sync_api import sync_playwright
def wait_page(page,expr,timeout=30000,arg=None):
    # Poll through the automation driver; page-side eval is disabled in production.
    deadline=time.monotonic()+timeout/1000
    while time.monotonic()<deadline:
        if page.evaluate(expr,arg):return
        page.wait_for_timeout(80)
    raise TimeoutError(expr)

from engine import HERE,run
root=Path(sys.argv[2] if len(sys.argv)>2 else 'feature_tests').resolve()
root.mkdir(exist_ok=True,parents=True)
(root/'partial.srt').write_text('1\n00:00:00,000 --> 00:00:07,000\n音频的基本原理。\n\n2\n00:00:16,000 --> 00:00:39,900\n频率和采样率。\n','utf8')
run('-i',HERE/'lesson.mp4','-i',root/'partial.srt','-map','0','-map','1','-c','copy','-c:s','mov_text',root/'partial.mp4')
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
 def verify(source):
    page.wait_for_selector('body:not(.busy)')
    if page.is_visible('#msg'):raise Exception(page.inner_text('#msg'))
    with sqlite3.connect(folder/'library.db') as db:
        data=json.loads(db.execute('select data from library order by rowid desc limit 1').fetchone()[0])
    db.close()
    print(data['source'],data['warning'],[(x['start'],x['end'],x['text']) for x in data['cues']][:4],flush=True)
    assert data['source']==source,errors
    assert page.is_checked('#cc')==(source!='画面字幕')
    click('transcript')
    assert source in page.get_attribute('#find','placeholder')
    assert not errors,errors
    return data
 try:
    page.goto(url);page.wait_for_selector('body:not(.busy)')
    def idle():
        page.wait_for_selector('body:not(.busy)')
        if page.is_visible('#msg'):raise AssertionError(page.inner_text('#msg'))
        assert not errors,errors
    def submenu(name):
        click('submore');click(name);idle()
    page.set_input_files('#file',str(root/'partial.mp4'))
    first=verify('内嵌字幕')
    assert first['options']['gapMin']==6 and first['gapReport'][0]['reason']=='疑似漏字幕'
    assert [c['origin'] for c in first['cues']]==['内嵌字幕','补听','内嵌字幕']
    assert 7<=first['cues'][1]['start']<first['cues'][1]['end']<=16
    assert page.locator('.cue').count()==3 and '补听' in page.inner_text('#entries')
    click('labLaunch');click('stage5')
    assert '疑似漏字幕' in page.inner_text('#inspect')
    wait_page(page,"document.querySelector('#preview').readyState>=3")
    page.wait_for_timeout(1350)
    page.screenshot(path=str(root/'stats.png'))
    page.locator('.gapline button').first.scroll_into_view_if_needed()
    page.locator('.gapline button').first.click()
    wait_page(page,"Math.abs(document.querySelector('#preview').currentTime-7)<1")
    wait_page(page,"document.querySelector('#preview').currentTime>=9.25")
    page.locator('#preview').evaluate('v=>v.pause()')
    page.wait_for_timeout(450)
    page.screenshot(path=str(root/'gaps.png'))
    click('back')
    page.locator('.cue button').first.click()
    area=page.locator('#lane').bounding_box()
    def at(x):return (area['x']+x*area['width'],area['y']+area['height']/2)
    page.mouse.move(*at(7/9.5));page.mouse.down();page.mouse.move(*at(.66),steps=8);page.mouse.up()
    assert 6<float(page.input_value('#tb'))<6.6
    click('repeat');page.wait_for_timeout(500)
    assert not page.locator('#video').evaluate('v=>v.paused')
    click('repeat')
    page.mouse.click(*at(.3))
    page.locator('#words').evaluate('e=>e.setSelectionRange(3,3)')
    page.screenshot(path=str(root/'editor.png'))
    click('splitCue');idle()
    assert page.locator('.cue').count()==4
    page.locator('.cue button').first.click()
    page.on('dialog',lambda dialog:dialog.accept())
    click('joinCue');idle()
    assert page.locator('.cue').count()==3
    submenu('undoCue');assert page.locator('.cue').count()==4
    submenu('redoCue');assert page.locator('.cue').count()==3
    submenu('terms')
    page.locator('#termList input').first.fill('音频')
    page.locator('#termList input').nth(1).fill('声音')
    click('saveTerms')
    wait_page(page,"document.querySelector('#termMsg').textContent.includes('已保存')")
    page.screenshot(path=str(root/'dictionary.png'))
    click('applyTerms');idle()
    assert '声音的基本原理' in page.inner_text('#entries')
    submenu('undoCue');assert '音频的基本原理' in page.inner_text('#entries')
    submenu('terms')
    assert page.locator('#termList input').first.input_value()=='音频'
    page.keyboard.press('Escape')
    click('more');click('cfg')
    page.select_option('#gapMin','10')
    click('again')
    second=verify('内嵌字幕')
    assert second['options']['gapMin']==10 and second['gapReport'][0]['reason']=='短间隔'
    assert [c['text'] for c in second['cues']]==[first['cues'][i]['text'] for i in [0,2]]
    click('more');click('cfg')
    page.select_option('#gapMin','6')
    page.uncheck('#fillGaps')
    click('again')
    third=verify('内嵌字幕')
    assert third['gapReport'][0]['reason']=='疑似漏字幕' and len(third['cues'])==2
    print('PASS partial captions, timeline editing, term library and stats')
 finally:
    page.request.post(url.replace('/?','/quit?'),headers={'X-FrameNote':'1'},timeout=3000)
    browser.close()
    proc.wait(timeout=20)

