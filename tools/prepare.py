"""Restore local assets from the two release ZIPs, without online downloads."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = json.loads(Path(__file__).with_name('assets.json').read_text('utf-8'))


def digest(file):
    with file.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def prepare(release):
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        staging = Path(tmp)
        waiting = []
        with zipfile.ZipFile(release/'FrameNote-R4-Connect-Win64.zip') as app, \
             zipfile.ZipFile(release/'FrameNote-R4-Connect-DevModels.zip') as dev:
            for name, expected in FILES.items():
                target = ROOT/name
                if not target.resolve().is_relative_to(ROOT):
                    raise ValueError(name)
                if target.exists():
                    if digest(target) != expected:
                        raise ValueError(f'已存在不同版本的文件，保留原文件。{name}')
                    continue
                source, entry = dev, name
                if name.startswith('Writer/'):
                    source, entry = app, 'Windows/' + name
                elif name.startswith('support/'):
                    source, entry = app, 'Windows/' + target.name
                staged = staging/name
                staged.parent.mkdir(parents=True, exist_ok=True)
                with source.open(entry) as stream, staged.open('xb') as dest:
                    shutil.copyfileobj(stream, dest, 1024*1024)
                if digest(staged) != expected:
                    raise ValueError(f'文件校验失败。{name}')
                waiting.append((staged, target))
        for staged, target in waiting:
            target.parent.mkdir(parents=True, exist_ok=True)
            staged.rename(target)
    print(f'已校验 {len(FILES)} 个文件，恢复 {len(waiting)} 个文件。')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release', type=Path, help='包含两个原始 ZIP 的目录')
    prepare(parser.parse_args().release)
