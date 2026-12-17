"""Generate the deterministic 24-second lesson and its synthetic soundtrack."""
import math, subprocess, wave, tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import imageio_ffmpeg

def generate(destination):
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        frames=[]
        for i,(title,sub,bg,fg) in enumerate([
            ('认识波形','WAVEFORM','#102c38','#76f5c6'),
            ('振幅与能量','AMPLITUDE','#541d37','#ffb19f'),
            ('声音的频率','FREQUENCY','#152163','#aebaff'),
            ('静音检测','SILENCE','#392355','#edb0fe'),
            ('片段与时间轴','TIMELINE','#154435','#efe37e')]):
            im=Image.new('RGB',(960,540),bg)
            d=ImageDraw.Draw(im)
            def label(x,y,t,n,c=fg):
                d.text((x,y),t,font=ImageFont.truetype('msyhbd.ttc',n),fill=c)
            label(55,42,'SOUND LAB     /     0'+str(i+1),22)
            label(55,116,title,64,'white')
            label(58,213,sub,26)
            for k in range(106):
                a=math.sin(k*.095*(i+1))**2
                h=int((.25+.75*a)*85*(.12 if i==3 else 1))
                d.rounded_rectangle((56+k*8,386-h,60+k*8,386+h),2,fg)
            im.save(base/f'{i}.png')
        for i,j in enumerate([0,1,2,1,3,4]):
            (base/f'f{i}.png').write_bytes((base/f'{j}.png').read_bytes())
            t=np.arange(4*16000)/16000
            frames.append(np.sin(2*np.pi*(220+55*j)*t)*[.05,.12,.035,.18,0,.07][i]*np.sin(np.pi*t)**2)
        with wave.open(str(base/'tone.wav'),'wb') as f:
            f.setparams((1,2,16000,0,'NONE','NONE'))
            f.writeframes((np.concatenate(frames)*32767).astype('<i2').tobytes())
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-loglevel','error','-y','-framerate','1/4','-i',str(base/'f%d.png'),'-i',str(base/'tone.wav'),'-vf','fps=24,drawbox=x=0:y=530:w=960:h=10:color=black:t=fill','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',str(destination)],check=True)
if __name__=='__main__':
    generate(Path(__file__).with_name('demo.mp4'))
