"""Optional source-only setup. Official pinned CPU runtime/model, no cloud inference."""
import hashlib,json,sys,urllib.request,zipfile,tempfile,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
manifest=json.loads((ROOT/'config/voice-manifest.json').read_text())
folder=ROOT/'voice-runtime';folder.mkdir(exist_ok=True)
if sys.platform!='win32':raise SystemExit('Build whisper.cpp for your OS and put the CLI at voice-runtime/bin/whisper-cli; download the multilingual model described in config/voice-manifest.json.')
def download(url,path):
    request=urllib.request.Request(url,headers={'User-Agent':'SafePlace-Voice-Setup/2.3'})
    with urllib.request.urlopen(request,timeout=120) as src,path.open('wb') as out:shutil.copyfileobj(src,out)
model=folder/manifest['model']
if not model.exists() or hashlib.file_digest(model.open('rb'),'sha256').hexdigest()!=manifest['sha256']:
    part=model.with_suffix('.partial')
    url=f"https://huggingface.co/ggerganov/whisper.cpp/resolve/{manifest['model_revision']}/{manifest['model']}"
    print('Downloading multilingual model (190 MB)...',flush=True);download(url,part)
    with part.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
    if actual!=manifest['sha256']:part.unlink();raise SystemExit('Model checksum mismatch; setup stopped.')
    part.replace(model)
with tempfile.TemporaryDirectory() as td:
    archive=Path(td)/'runtime.zip';download(manifest['sources']['runtime.zip'],archive)
    target=folder/'Release';target.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            name=Path(info.filename).name
            if name=='whisper-cli.exe' or (name.startswith('ggml') and name.endswith('.dll')) or name=='whisper.dll':
                (target/name).write_bytes(z.read(info))
download(manifest['sources']['LICENSE.txt'],folder/'LICENSE.txt')
download('https://raw.githubusercontent.com/openai/whisper/main/LICENSE',folder/'MODEL-LICENSE.txt')
(folder/'manifest.json').write_text(json.dumps(manifest,indent=2))
print('Local speech engine ready. Restart SafePlace if necessary.')
