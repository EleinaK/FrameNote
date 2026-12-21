from PIL import Image,ImageDraw,ImageFont
from pathlib import Path
import zipfile,json,html
from engine import run
from digest import outline
from fusion import TITLE,VERSION

def timestamp(t):
    return f'{int(t)//60:02}:{t%60:04.1f}'

def wrap(draw,font,s,width):
    line=''
    for c in s:
        if c=='\n' or draw.textlength(line+c,font=font)>width:
            yield line
            line=''
        if c!='\n': line+=c
    yield line

def export(folder,d,kind,out):
    rows=sorted((r for r in d['rows'] if r['keep']),key=lambda r:r['t'])
    if kind=='json':
        out.write_text(json.dumps(d,ensure_ascii=False,indent=2),'utf8')
        return
    if not rows: raise ValueError('请先勾选至少一个关键帧。')
    if kind in ('zip','md'):
        lines=['# '+TITLE, 'FrameNote '+VERSION,html.escape(outline(d)).replace('\n','  \n')]
        with zipfile.ZipFile(out,'w') as z:
            for r in rows:
                z.write(folder/r['file'],r['file'])
                lines.extend(['## '+timestamp(r['t']),f"![]({r['file']})",'画面文字 · '+html.escape(r['text']),'讲解 · '+html.escape(r.get('speech','')),'笔记 · '+html.escape(r['note'])])
            if kind=='md': z.writestr('notes.md','\n\n'.join(lines))
    elif kind=='jpg':
        if len(rows)>120: raise ValueError('长图最多 120 张，请减少勾选数量。')
        canvas=Image.new('RGB',(1008,88+320*((len(rows)+1)//2)),'#101821')
        draw=ImageDraw.Draw(canvas)
        font=ImageFont.truetype('msyhbd.ttc',22)
        draw.text((24,20),'FrameNote '+VERSION+'    /    '+d['name'][:45],font=font,fill='#6cedc4')
        for i,r in enumerate(rows):
            x,y=24+488*(i%2),78+320*(i//2)
            canvas.paste(Image.open(folder/r['file']).resize((472,266)),(x,y))
            draw.text((x,y+270),timestamp(r['t'])+'    '+r['note'][:15],font=font,fill='white')
        canvas.save(out,quality=92)
    elif kind=='pdf':
        if len(rows)>100: raise ValueError('PDF 每次最多 100 张。')
        font=ImageFont.truetype('msyh.ttc',23)
        first=True
        for r in rows:
            page=Image.new('RGB',(1000,1414),'white')
            draw=ImageDraw.Draw(page)
            draw.text((60,52),'FrameNote '+VERSION+'    /    '+timestamp(r['t']),font=font,fill='#097566')
            page.paste(Image.open(folder/r['file']).resize((880,495)),(60,123))
            y=668
            for line in wrap(draw,font,(outline(d)+'\n\n' if r is rows[0] else '')+'笔记   '+r['note']+'\n\nOCR   '+r['text']+'\n\n讲解   '+r.get('speech',''),870):
                if y>1330:
                    page.save(out,'PDF',append=not first,resolution=120)
                    first=False
                    page=Image.new('RGB',(1000,1414),'white')
                    draw=ImageDraw.Draw(page)
                    y=65
                draw.text((60,y),line,font=font,fill='#192733')
                y+=36
            page.save(out,'PDF',append=not first,resolution=120)
            first=False
    else: raise ValueError('未知格式')

def clip(folder,spans,out,duration):
    if not 1<=len(spans)<=40: raise ValueError('请选择 1 到 40 段')
    parts=[]
    for i,(a,b) in enumerate(spans):
        a,b=map(float,(a,b))
        if not 0<=a<b<=duration+.01: raise ValueError('请检查起点、终点秒数。')
        part=out.parent/f'p{i}.mp4'
        run('-ss',a,'-i',folder/'video.mp4','-t',b-a,'-c:v','libx264','-preset','veryfast','-c:a','aac',part)
        parts.append('file '+part.name)
    listing=out.parent/'parts.txt'
    listing.write_text('\n'.join(parts),'ascii')
    run('-f','concat','-safe','1','-i',listing,'-c','copy','-movflags','+faststart',out)
