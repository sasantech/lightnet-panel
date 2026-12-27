"""Install the pinned upstream executable on the panel host, never run it here."""
import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

URL = 'https://github.com/AminMGMT/BackPack/releases/download/v2.1.0/backpack_linux_amd64.tar.gz'
ARCHIVE = '40085b14211e496b8f54888d17414544af3ee45e5bf95bef5dcbb858af7c7a38'
BINARY = '68d4fc3d64c43a7cf6fe4a0d071ebfc278cddbe960d03684a0f5aff6f5d2e239'
NAME = 'backpack-2.1.0'


def download(path,url=URL):
    subprocess.run(['curl','-q','-fsSL','--proto','=https','--proto-redir','=https',
                    '--retry','2','--max-time','180','--max-filesize','40000000',
                    '-o',str(path),url],check=True)


def install(folder):
    # engine_access.py verifies and locks the parent directory before this runs.
    target = folder / NAME
    if target.is_symlink():
        raise ValueError('Refusing engine symlink')
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == BINARY:
        return
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        archive = Path(tmp) / 'release'
        download(archive)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE:
            raise ValueError('Backpack archive checksum mismatch')
        with tarfile.open(archive, 'r:gz') as package:
            entry = package.getmember('backpack')
            if not entry.isfile() or entry.size != 36535496:
                raise ValueError('Unexpected Backpack package')
            data = package.extractfile(entry).read()
        if hashlib.sha256(data).hexdigest() != BINARY:
            raise ValueError('Backpack binary checksum mismatch')
        new = Path(tmp) / NAME
        new.write_bytes(data)
        os.chown(new, 0, 10001)
        new.chmod(0o640)
        os.replace(new, target)


PACKAGES = (
    ('SagerNet/sing-box/releases/download/v1.14.2/sing-box-1.14.2-linux-amd64.tar.gz',
     'a684484d7477d1437282ee411f4d131d0340aaad60a7868841ebd5d87dd8a0c6',
     'sing-box-1.14.2-linux-amd64/',('sing-box','libcronet.so')),
    ('klzgrad/naiveproxy/releases/download/v154.0.8037.49-5/naiveproxy-v154.0.8037.49-5-linux-x64.tar.xz',
     '80214dfea1767f6ecf63a3a79dc9f48b203460f51abc609357fff48dd5844c7d',
     'naiveproxy-v154.0.8037.49-5-linux-x64/',('naive',)),
    ('XTLS/Xray-core/releases/download/v26.3.27/Xray-linux-64.zip',
     '23cd9af937744d97776ee35ecad4972cf4b2109d1e0fe6be9930467608f7c8ae','',('xray',)),
)


def helpers(folder):
    import runpy
    import zipfile
    expected=runpy.run_path(str(Path(__file__).resolve().parents[1]/'bp_assets.py'))['HELPERS']
    for asset,checksum,prefix,names in PACKAGES:
        paths={name:folder/('bp210-'+name) for name in names}
        if any(path.is_symlink() for path in paths.values()):
            raise ValueError('Refusing helper symlink')
        if all(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==expected[name][1]
               for name,path in paths.items()):
            continue
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            archive=Path(tmp)/'download'
            download(archive,'https://github.com/'+asset)
            if hashlib.sha256(archive.read_bytes()).hexdigest()!=checksum:
                raise ValueError('Helper archive checksum mismatch')
            with (tarfile.open(archive) if prefix else zipfile.ZipFile(archive)) as package:
                for name,target in paths.items():
                    data=package.extractfile(prefix+name).read() if prefix else package.read(name)
                    if (len(data),hashlib.sha256(data).hexdigest())!=expected[name]:
                        raise ValueError('Helper checksum mismatch')
                    new=Path(tmp)/name
                    new.write_bytes(data)
                    os.chown(new,0,10001)
                    new.chmod(0o640)
                    os.replace(new,target)


if __name__ == '__main__':
    install(Path('engines'))
    helpers(Path('engines'))
