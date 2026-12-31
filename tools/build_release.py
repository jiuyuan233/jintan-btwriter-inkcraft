"""Build a release solely from committed blobs; keep BAT files usable with cmd.exe."""
from pathlib import Path
from hashlib import sha256
import argparse
import re
import subprocess
import zipfile


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('tag')
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    if not re.fullmatch(r'v\d+\.\d+\.\d+',args.tag):
        raise SystemExit('Invalid release tag')
    def git(*options):
        return subprocess.check_output(['git', *options])
    head = git('rev-parse','HEAD').strip().decode()
    if git('rev-parse',args.tag+'^{commit}').strip().decode() != head:
        raise SystemExit('Tag does not match current commit')
    args.output.mkdir(parents=True,exist_ok=True)
    target=args.output / f'jintan-inkcraft-pack-{args.tag}.zip'
    entries=git('ls-tree','-rz',head).split(b'\0')[:-1]
    hashes={}
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for entry in entries:
            info,raw=entry.split(b'\t',1)
            name=raw.decode()
            if not info.startswith(b'100') or re.search(r'[\x00-\x1f\x7f]',name):
                raise SystemExit(f'Unexpected entry {name!r}')
            content=git('cat-file','blob',info.split()[-1].decode())
            if name.endswith('.bat'):
                content=content.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
            hashes[name]=sha256(content).digest()
            z.writestr(zipfile.ZipInfo(name),content,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
    with zipfile.ZipFile(target) as z:
        if z.testzip() or len(z.namelist())!=len(hashes) or any(sha256(z.read(k)).digest()!=v for k,v in hashes.items()):
            raise SystemExit('Readback failed')
    checksum=sha256(target.read_bytes()).hexdigest()
    target.with_suffix('.zip.sha256').write_bytes(f'{checksum}  {target.name}\n'.encode())
    print(head, len(hashes), checksum)

if __name__=='__main__':main()
