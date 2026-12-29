"""Clean release builder: no private state, chatbot weights, keys, SDKs or build caches; Windows includes local speech weights."""
import argparse
import hashlib
import json
import os
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--output-folder',type=Path,default=ROOT.parent/'SafePlace-Home-Downloads')
args=parser.parse_args();args.output_folder.mkdir(parents=True,exist_ok=True)
excluded={'node_modules','__pycache__','.pytest_cache','.dart_tool','.git','.gradle','build','.idea','ephemeral','.secrets','edge-data','.venv'}
def eligible(path):
    rel=path.relative_to(ROOT)
    if excluded.intersection(rel.parts) or rel.parts[0] in ['data','development']:return False
    if rel.parts[:2]==('models','store'):return False
    if rel.as_posix() in ['config/settings.json','config/ai-runtime.json']:return False
    if path.name in ['local.properties','.flutter-plugins-dependencies','server.pid','pi-config.json','demo-readings.json']:return False
    if path.suffix.lower() in ['.sqlite3','.sqlite','.db','.log','.pid','.keystore','.jks','.p12','.pfx','.mobileprovision','.ipa','.gguf','.key']:return False
    if '/ios/' in '/'+rel.as_posix().lower()+'/':return False
    return True

files=[]
for folder,dirs,names in os.walk(ROOT,followlinks=False):
    dirs[:]=[d for d in dirs if d not in excluded and not os.path.isjunction(Path(folder)/d)]
    for name in names:
        path=Path(folder)/name
        if eligible(path):files.append(path)

checks={}
for kind in ['Source','Windows-x64']:
    target=args.output_folder/f'SafePlace-Home-{kind}.zip'
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as z:
        for path in files:
            rel=path.relative_to(ROOT)
            if kind=='Source' and rel.parts[0] in ['runtime','ai-runtime','tools','voice-runtime']:continue
            if kind=='Source' and path.suffix.lower()=='.apk':continue
            z.write(path,Path('SafePlace-Home')/rel)
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        names=z.namelist()
        assert not any('/data/' in n or '/models/store/' in n or n.endswith(('.keystore','.jks','.gguf')) for n in names)
    with target.open('rb') as f:checksum=hashlib.file_digest(f,'sha256').hexdigest()
    checks[target.name]={'bytes':target.stat().st_size,'sha256':checksum}
    print(target.name,target.stat().st_size,'bytes',flush=True)
(args.output_folder/'package-checksums.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
