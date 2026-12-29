"""Export/import ONLY the pinned Ollama model, with streamed SHA256 checks.

Do not copy a whole user profile. Normal application ZIPs exclude all weights.
"""
import argparse
import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
LOCK=json.loads((ROOT/'models/models.lock.json').read_text(encoding='utf-8'))
parser=argparse.ArgumentParser()
parser.add_argument('operation',choices=['export','import'])
parser.add_argument('archive',type=Path)
parser.add_argument('--models-dir',type=Path,default=ROOT/'models/store')
args=parser.parse_args()
manifest=Path('manifests/registry.ollama.ai/library/qwen3/4b')
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def names(raw):
    data=json.loads(raw)
    blobs=[data['config']['digest']]+[v['digest'] for v in data['layers']]
    return [manifest]+[Path('blobs')/v.replace(':','-') for v in blobs]

if args.operation=='export':
    if args.archive.exists():raise SystemExit('Choose a new archive filename; no existing file will be overwritten.')
    path=args.models_dir/manifest
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=LOCK['digest']:raise SystemExit('Installed model is not the pinned revision.')
    selected=names(raw);checks={}
    for rel in selected:
        checksum=digest(args.models_dir/rel)
        if rel.parts[0]=='blobs' and checksum!=rel.name.removeprefix('sha256-'):raise SystemExit('Corrupt model blob')
        checks[rel.as_posix()]=checksum
    with zipfile.ZipFile(args.archive,'w',zipfile.ZIP_STORED,allowZip64=True) as z:
        for rel in selected:z.write(args.models_dir/rel,rel.as_posix())
        z.writestr('bundle-checksums.json',json.dumps(checks,indent=2))
        z.writestr('models.lock.json',json.dumps(LOCK,indent=2))
        z.write(ROOT/'models/MODEL-LICENSE.txt','MODEL-LICENSE.txt')
    print('Exported pinned model only:',args.archive)
else:
    with zipfile.ZipFile(args.archive) as z:
        raw=z.read(manifest.as_posix())
        if hashlib.sha256(raw).hexdigest()!=LOCK['digest']:raise SystemExit('Bundle model revision does not match the application lock.')
        allowed=names(raw);checks=json.loads(z.read('bundle-checksums.json'))
        for rel in allowed:
            target=(args.models_dir/rel).resolve()
            if not target.is_relative_to(args.models_dir.resolve()):raise SystemExit('Unsafe bundle path')
            if target.exists():
                if digest(target)!=checks[rel.as_posix()]:raise SystemExit('Conflicting existing model file; no overwrite performed')
                continue
            target.parent.mkdir(parents=True,exist_ok=True)
            temp=target.with_name(target.name+'.safeplace-import')
            with z.open(rel.as_posix()) as source,temp.open('wb') as dest:shutil.copyfileobj(source,dest,1024*1024)
            actual=digest(temp)
            if actual!=checks[rel.as_posix()] or (rel.parts[0]=='blobs' and actual!=rel.name.removeprefix('sha256-')):
                raise SystemExit('Integrity check failed; temporary file was not installed')
            temp.replace(target)
    print('Pinned model imported. Start/restart Ollama and open SafePlace.')
