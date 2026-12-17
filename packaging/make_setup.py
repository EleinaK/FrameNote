"""Compile the per-user offline installer using Unicode NSIS 3 on Windows."""
from pathlib import Path
import argparse, subprocess, tempfile
ROOT=Path(__file__).resolve().parent.parent
parser=argparse.ArgumentParser()
parser.add_argument('--payload',type=Path,default=ROOT/'dist')
parser.add_argument('--output',type=Path,default=ROOT/'release')
parser.add_argument('--nsis',default='makensis.exe')
args=parser.parse_args()
target=args.output.resolve()
target.mkdir(exist_ok=True,parents=True)
payload=args.payload.resolve()
assert (payload/'FrameNote42.exe').is_file()
assert (payload/'Writer/qwen2.5-1.5b-instruct-q4_k_m.gguf').stat().st_size==1117320736
assert (payload/'Writer/llama-completion.exe').is_file()
files=[p for p in payload.iterdir() if p.name in {'FrameNote42.exe','使用说明.txt','第三方许可.zip'}]
files+=list((payload/'Writer').glob('*'))
files+=list((ROOT/'notices').glob('*'))
install=[];remove=[];size=0
for f in sorted(files):
    if not f.is_file() or f.is_symlink():raise ValueError(f)
    sub='' if f.parent==payload else '\\'+f.parent.name
    if '$' in str(f):raise ValueError('Use paths without a dollar sign')
    install.extend([f'  SetOutPath "$INSTDIR{sub}"',f'  File "{f}"'])
    remove.append(f'  Delete "$INSTDIR{sub}\\{f.name}"')
    size+=f.stat().st_size
for folder in ('Writer','notices'):remove.append(f'  RMDir "$INSTDIR\\{folder}"')
output=target/'FrameNote-4.2.0-Windows-x64-Setup.exe'
source=(ROOT/'packaging/installer.nsi').read_text('utf-8')
source=source.replace('@OUTPUT@',str(output)).replace('@KIB@',str((size+1023)//1024))
source=source.replace('@INSTALL@','\n'.join(install)).replace('@REMOVE@','\n'.join(remove))
with tempfile.TemporaryDirectory() as tmp:
    script=Path(tmp)/'setup.nsi'
    script.write_text(source,'utf-8-sig')
    subprocess.run([args.nsis,'/V2',str(script)],check=True)
print(output,output.stat().st_size)

