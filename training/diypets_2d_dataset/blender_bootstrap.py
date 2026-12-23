
"""Pinned official headless Blender binary, no system package manager."""
import hashlib,os,re,shutil,subprocess,tempfile,time
from pathlib import Path
VERSION='4.2.17'
BASE='https://download.blender.org/release/Blender4.2/'
ARCHIVE=f'blender-{VERSION}-linux-x64.tar.xz'
MIRRORS=(BASE,'https://mirror.blender.org/release/Blender4.2/','https://ftp.blender.org/release/Blender4.2/')

def version(binary):
    out=subprocess.run([str(binary),'-b','--version'],capture_output=True,text=True,check=True,timeout=15).stdout
    line=next((s for s in out.splitlines() if s.startswith('Blender ')),None)
    if not line or not re.match(r'Blender 4\.2(?:\.|\b)',line): raise RuntimeError('expected Blender 4.2 LTS')
    return line

def download(url,path,timeout):
    subprocess.run(['curl','--fail','--location','--silent','--show-error','--retry','2','--retry-delay','1','--connect-timeout','10','--max-time',str(max(1,int(timeout))), '--proto','=https','--proto-redir','=https','-o',str(path),url],check=True,timeout=timeout+2)

def official_download(name,path,remaining,attempt_limit):
    errors=[]
    for base in MIRRORS:
        try:
            path.unlink(missing_ok=True)
            download(base+name,path,min(attempt_limit,remaining()))
            return
        except (OSError,subprocess.SubprocessError) as exc:
            errors.append(str(exc)); print('Blender mirror failed',base,name,str(exc),flush=True)
            if remaining()<=2: break
    raise RuntimeError('all official Blender mirrors failed: '+ '; '.join(errors))

def bootstrap(root='/tmp/blender',timeout=240):
    start=time.monotonic()
    def remaining(): return max(1,timeout-(time.monotonic()-start))
    root=Path(root)
    for binary in (shutil.which('blender'),root/f'blender-{VERSION}-linux-x64'/'blender'):
        if binary and Path(binary).is_file():
            try: return str(binary),version(binary)
            except (RuntimeError,subprocess.SubprocessError): pass
    root.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as d:
        d=Path(d); archive=d/ARCHIVE; sums=d/'sha256'
        official_download(f'blender-{VERSION}.sha256',sums,remaining,30)
        matches=[line.split()[0] for line in sums.read_text().splitlines() if len(line.split())==2 and line.split()[1].lstrip('*')==ARCHIVE]
        if len(matches)!=1 or not re.fullmatch(r'[a-fA-F0-9]{64}',matches[0]): raise RuntimeError('missing official archive checksum')
        official_download(ARCHIVE,archive,remaining,110)
        with archive.open('rb') as h: actual=hashlib.file_digest(h,'sha256').hexdigest()
        if actual!=matches[0].lower(): raise RuntimeError('Blender archive checksum mismatch')
        subprocess.run(['tar','-xJf',str(archive),'-C',str(d),'--no-same-owner','--no-same-permissions'],check=True,timeout=remaining())
        extracted=d/f'blender-{VERSION}-linux-x64'; binary=extracted/'blender'
        info=version(binary)
        dest=root/extracted.name
        if dest.exists(): shutil.rmtree(dest)
        extracted.rename(dest)
        return str(dest/'blender'),info
