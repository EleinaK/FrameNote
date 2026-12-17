from pathlib import Path
import sys
import os,subprocess,time,tempfile,json,sqlite3
from playwright.sync_api import sync_playwright
from engine import HERE,run
root=Path(sys.argv[2] if len(sys.argv)>2 else 'fusion_tests').resolve()
root.mkdir(exist_ok=True,parents=True)
(root/'cross.srt').write_text('1\n00:00:00,000 --> 00:00:07,000\n声音可以用波形表式，横轴是时间，纵轴是振幅。\n\n2\n00:00:08,000 --> 00:00:13,000\n振幅越大，通常听到的声音就越响。\n','utf8')
run('-i',HERE/'lesson.mp4','-i',root/'cross.srt','-map','0','-map','1','-c','copy','-c:s','mov_text',root/'cross.mp4')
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
    click('more');click('about31')
    assert '会议及授课类视频' in page.inner_text('#product31')
    page.keyboard.press('Escape')
    click('more');click('cfg')
    assert not page.is_checked('#verifyVoice')
    page.check('#verifyVoice')
    page.uncheck('#fillGaps')
    page.keyboard.press('Escape')
    page.set_input_files('#file',str(root/'cross.mp4'))
    data=verify('内嵌字幕')
    assert len(data['voiceCheck'])>=4 and len(data['cues'])==2
    assert '表式' in data['cues'][0]['text']
    click('labLaunch');click('stage3')
    page.wait_for_timeout(1600)
    print(page.inner_text('#inspect'))
    assert '两路对照一致' in page.inner_text('#inspect')
    page.screenshot(path=str(root/'fusion.png'))
    page.set_viewport_size(dict(width=390,height=844))
    page.wait_for_timeout(400)
    assert page.locator('#detail').evaluate('e=>e.scrollWidth<=e.clientWidth+2')
    page.screenshot(path=str(root/'mobile.png'))
    page.set_viewport_size(dict(width=1440,height=1000))
    page.get_by_role('button',name='打开校订').click()
    assert '表式' in page.input_value('#words')
    click('accept31')
    assert '表示' in page.input_value('#words')
    click('apply');idle()
    assert '表式' not in page.inner_text('#entries')
    page.locator('.cue button').first.click()
    assert '表式' in page.inner_text('#suggest')
    page.keyboard.press('Escape')
    submenu('undoCue')
    assert '表式' in page.inner_text('#entries')
    click('labLaunch');click('stage5')
    assert '交叉校验' in page.inner_text('#inspect')
    print('PASS independent ASR, OCR, original retention, undo and metrics')
 finally:
    page.request.post(url.replace('/?','/quit?'),headers={'X-FrameNote':'1'},timeout=3000)
    browser.close()
    proc.wait(timeout=20)

