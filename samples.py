"""Synthesize two public demo inputs locally with Windows SAPI and FFmpeg."""
from engine import run,HERE
from PIL import Image,ImageDraw,ImageFont
import subprocess,tempfile,wave,base64,json
from pathlib import Path

scripts={
'lesson':[
('声音与波形','声音可以用波形表示，横轴是时间，纵轴是振幅。'),
('振幅与音量','振幅越大，通常听到的声音就越响。'),
('频率与音调','频率是每秒振动的次数，单位是赫兹。'),
('采样与还原','采样率决定了每秒记录多少个声音样本。'),
('复习与练习','请大家课后比较两段录音，观察波形的区别。')],
'meeting':[
('本周项目例会','今天我们讨论系统上线计划，重点是测试和文档。'),
('发布方案','我们决定采用本地部署方案，先完成内部测试。'),
('测试分工','小王负责整理测试报告，周五之前提交。'),
('文档分工','小李负责更新使用说明，明天下午完成。'),
('待确认事项','正式发布时间还没有确定，需要下次会议继续讨论。')]}
def build(mode):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        lines=scripts[mode]
        (root/'lines.json').write_text(json.dumps([x[1] for x in lines]),'ascii')
        cmd="""$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice('Microsoft Huihui Desktop')
$i=0
foreach($line in (Get-Content lines.json -Raw | ConvertFrom-Json)){
$s.SetOutputToWaveFile("$PWD\\$i.wav")
$s.Speak($line)
$s.SetOutputToNull()
$i++
}
$s.Dispose()"""
        subprocess.run(['powershell.exe','-NoProfile','-EncodedCommand',base64.b64encode(cmd.encode('utf-16-le')).decode()],cwd=root,check=True)
        for i,(title,text) in enumerate(lines):
            bg,fg=[('#113b43','#91f1db'),('#333267','#c8c2ff'),('#632842','#ffcca9'),('#163461','#80dbff'),('#264136','#f5e692')][i]
            image=Image.new('RGB',(1280,720),bg)
            pen=ImageDraw.Draw(image)
            def label(x,y,v,size,color=fg):
                pen.text((x,y),v,font=ImageFont.truetype('msyhbd.ttc',size),fill=color)
            label(85,68,('声学入门    /    AUDIO LAB' if mode=='lesson' else '项目例会    /    WEEKLY REVIEW'),30)
            label(1070,68,'0'+str(i+1)+' / 05',29)
            pen.line((85,146,1195,146),fg,2)
            label(85,233,title,82,'white')
            label(88,392,text,36)
            for k in range(5):
                pen.rounded_rectangle((88+222*k,610,294+222*k,621),5,fg if k<=i else '#83939c')
            image.save(root/f'{i}.png')
            with wave.open(str(root/f'{i}.wav')) as f:
                assert f.getnframes()/f.getframerate()<7.4
            run('-loop','1','-framerate','12','-i',root/f'{i}.png','-i',root/f'{i}.wav','-af','adelay=400:all=1,apad','-t','8','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',root/f'{i}.mp4')
        (root/'list.txt').write_text('\n'.join(f'file {i}.mp4' for i in range(5)))
        run('-f','concat','-i',root/'list.txt','-c','copy',HERE/f'{mode}.mp4')
if __name__=='__main__':
    for m in scripts: build(m)

