"""Prepare a local checkout from verified release assets, without network requests."""
import argparse, hashlib, json, os, shutil, tempfile, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('models',type=Path,help='FrameNote-4.2.0-DevModels.zip')
parser.add_argument('--installed',type=Path,default=Path(os.environ.get('LOCALAPPDATA','.'))/'Programs/FrameNote')
args=parser.parse_args()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
manifest=json.loads((ROOT/'packaging/assets.json').read_text('utf8'))
with zipfile.ZipFile(args.models) as z,tempfile.TemporaryDirectory(dir=ROOT) as tmp:
    changes=[]
    for key,expected in manifest.items():
        path=Path(key)
        if path.is_absolute() or '..' in path.parts:raise ValueError(key)
        dest=ROOT/path if path.parts[0] in ('models','semantic','Writer') else ROOT/'dist'/path
        if dest.exists():
            if sha(dest)!=expected:raise ValueError(f'Existing file differs, move it aside before retrying: {dest}')
            continue
        stage=Path(tmp)/key
        stage.parent.mkdir(exist_ok=True,parents=True)
        if path.parts[0] in ('models','semantic'):
            with z.open(key) as data,stage.open('wb') as f:shutil.copyfileobj(data,f,1024*1024)
        else:
            shutil.copyfile(args.installed/key,stage)
        if sha(stage)!=expected:raise ValueError(f'SHA-256 mismatch: {key}')
        changes.append((stage,dest))
    for stage,dest in changes:
        dest.parent.mkdir(exist_ok=True,parents=True)
        stage.rename(dest)
print(f'{len(manifest)} local files verified.')

