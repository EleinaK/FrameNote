"""Check runtime resources before copying the portable distribution."""
from prepare import FILES, ROOT, digest
import shutil

dest = ROOT/'dist'/'Windows'
if not (dest/'FrameNote-R4.exe').is_file():
    raise SystemExit('Build FrameNote-R4.exe first.')
for name, expected in FILES.items():
    path = ROOT/name
    if digest(path) != expected:
        raise SystemExit(f'Unexpected resource {name}')
    if name.startswith(('Writer/', 'support/')):
        target = dest/name if name.startswith('Writer/') else dest/path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
print(dest)
