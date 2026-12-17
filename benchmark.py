"""Small controlled experiments, no OCR or network required."""
import csv,tempfile,shutil
from pathlib import Path
from engine import analyse,DEFAULT,run,HERE,transcode,probe
from PIL import Image,ImageDraw

def evaluate(expected,actual,tolerance=.51):
    unmatched=list(expected)
    hits=0
    for t in actual:
        if not unmatched: break
        nearest=min(unmatched,key=lambda x:abs(t-x))
        if abs(nearest-t)<=tolerance:
            unmatched.remove(nearest)
            hits+=1
    return (round(hits/max(len(actual),1),3),round(hits/len(expected),3),
            round(2*hits/(len(actual)+len(expected)),3))

def build_subtle(folder):
    # Same background and nearly constant color distribution, three position changes.
    for i in range(4):
        im=Image.new('RGB',(640,360),'#f5f5f5')
        d=ImageDraw.Draw(im)
        for j in range(5): d.rectangle((60,35+j*55,560,44+j*55),'#c0ced4')
        d.rectangle((60,35+i*55,560,61+i*55),'#166858')
        im.save(folder/f'x{i}.png')
    run('-framerate','1/2','-i',folder/'x%d.png','-vf','fps=24','-c:v','libx264','-pix_fmt','yuv420p',folder/'video.mp4')

def main():
    with tempfile.TemporaryDirectory() as tmp,open('benchmark.csv','w',encoding='utf-8-sig',newline='') as out:
        writer=csv.writer(out)
        writer.writerow(['sample','method','fps','threshold','detected','precision','recall','F1','seconds'])
        f=Path(tmp)
        for case,truth in [('lesson',[4,8,12,16,20]),('subtle',[2,4,6])]:
            if case=='lesson': shutil.copyfile(HERE/'demo.mp4',f/'video.mp4')
            else: build_subtle(f)
            for method,hz,threshold in [('mix',2,.14),('hist',2,.14),('pixel',2,.14),('pixel',2,.025),('mix',1,.14),('mix',4,.14),('mix',8,.14)]:
                d=analyse(f,dict(DEFAULT,method=method,hz=hz,threshold=threshold,ocr=False))
                cuts=[r['start'] for r in d['rows'][1:]]
                stats=evaluate(truth,cuts)
                row=[case,method,hz,threshold,str(cuts),*stats,d['elapsed']]
                writer.writerow(row)
                print(*row)
                if case=='lesson' and method=='mix' and hz==2:
                    assert cuts==truth and d['rows'][3]['dup']==1 and len(d['silent'])==1
                if case=='subtle':
                    assert not d['wave']
                    if threshold==.025: assert cuts==truth
        run('-f','lavfi','-i','testsrc2=size=240x426:duration=3:rate=20','-c:v','libx264',f/'portrait.mkv')
        transcode(f/'portrait.mkv',f/'video.mp4')
        d=analyse(f,dict(DEFAULT,ocr=False))
        assert d['duration']==3 and not d['wave'] and d['rows']
        (f/'bad.mp4').write_bytes(b'bad')
        try: probe(f/'bad.mp4')
        except ValueError: print('PASS invalid input and silent portrait MKV')
        else: raise AssertionError
if __name__=='__main__': main()
