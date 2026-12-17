from pathlib import Path
import sys,asyncio
import os,subprocess,time,tempfile,json,sqlite3
from playwright.sync_api import sync_playwright
def wait_page(page,expr,timeout=30000,arg=None):
    # Poll through the automation driver; page-side eval is disabled in production.
    deadline=time.monotonic()+timeout/1000
    while time.monotonic()<deadline:
        if page.evaluate(expr,arg):return
        page.wait_for_timeout(80)
    raise TimeoutError(expr)

import captions
from engine import HERE,run
from PIL import Image,ImageFont,ImageDraw
root=Path(sys.argv[2] if len(sys.argv)>2 else 'subtitle_tests').resolve();root.mkdir(exist_ok=True,parents=True)
texts=['我们学习数据结构','使用队列保存数据','队列遵循先进先出']
(root/'demo.srt').write_text(''.join(f'{i+1}\n00:00:0{i*2},000 --> 00:00:0{i*2+2},000\n轨道文字{v}\n\n' for i,v in enumerate(texts)),'utf8')
for i,s in enumerate(texts):
 im=Image.new('RGB',(1280,720),'#123541')
 draw=ImageDraw.Draw(im)
 f=ImageFont.truetype('msyh.ttc',38)
 draw.text((640,645),s,font=f,anchor='mm',fill='white',stroke_width=2,stroke_fill='black')
 im.save(root/f'{i}.png')
run('-framerate','1/2','-i',root/'%d.png','-i',HERE/'lesson.mp4','-map','0:v','-map','1:a','-t','6','-r','24','-pix_fmt','yuv420p',root/'hard.mp4')
run('-i',root/'hard.mp4','-i',root/'demo.srt','-map','0','-map','1','-c','copy','-c:s','mov_text',root/'soft.mp4')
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
 def verify(source,expected=None):
    page.wait_for_selector('body:not(.busy)')
    if page.is_visible('#msg'):raise Exception(page.inner_text('#msg'))
    with sqlite3.connect(folder/'library.db') as db:
        data=json.loads(db.execute('select data from library order by rowid desc limit 1').fetchone()[0])
    db.close()
    print(data['source'],data['warning'],[(x['start'],x['end'],x['text']) for x in data['cues']][:4],flush=True)
    assert data['source']==source,errors
    if expected:
        assert [x['text'] for x in data['cues']]==expected
        assert all(abs(x['start']-2*i)<.34 and abs(x['end']-2*i-2)<.34 for i,x in enumerate(data['cues']))
    assert page.is_checked('#cc')==(source!='画面字幕')
    click('transcript')
    assert source in page.get_attribute('#find','placeholder')
    assert not errors,errors
 try:
    page.goto(url);page.wait_for_selector('body:not(.busy)')
    for name,source,expected in [('soft','内嵌字幕',['轨道文字'+s for s in texts]),('hard','画面字幕',texts)]:
        page.set_input_files('#file',str(root/(name+'.mp4')))
        verify(source,expected)
        wait_page(page,"document.querySelector('#video').readyState>=2")
        page.screenshot(path=str(root/(name+'.png')))
        click('more');click('cfg')
        if name=='hard':
            page.select_option('#captionMode','region')
            click('pickBox')
            area=page.locator('#cropCanvas').bounding_box()
            def move(x,y):page.mouse.move(area['x']+x*area['width'],area['y']+y*area['height'])
            move(.08,.78);page.mouse.down();move(.93,.99);page.mouse.up()
            page.screenshot(path=str(root/'region.png'))
            click('applyBox')
        click('again');verify(source,expected)
    page.set_input_files('#file',str(HERE/'lesson.mp4'));verify('本地听写')
    print('PASS source priority, reanalysis, region, fallback')
 finally:
    page.request.post(url.replace('/?','/quit?'),headers={'X-FrameNote':'1'},timeout=3000)
    browser.close()
    proc.wait(timeout=20)

