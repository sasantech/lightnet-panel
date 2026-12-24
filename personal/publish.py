"""Atomically install the matching certificate and key for the unprivileged proxy."""
import hashlib
import os
import ssl
import sys
from pathlib import Path

src = Path(sys.argv[1])
root = Path("/tls")
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(src/"fullchain.pem",src/"privkey.pem")
name = hashlib.sha256((src/"fullchain.pem").read_bytes()).hexdigest()
dest = root/name
if (root/"current").resolve() == dest:
    sys.exit(0)
dest.mkdir(mode=0o700,exist_ok=True)
for f in ("fullchain.pem","privkey.pem"):
    target = dest/f
    target.write_bytes((src/f).read_bytes())
    target.chmod(0o400)
    os.chown(target,10001,10001)
os.chown(dest,10001,10001)
tmp = root/"next"
tmp.unlink(missing_ok=True)
tmp.symlink_to(name)
tmp.replace(root/"current")
for old in root.iterdir():
    if old!=dest and not old.is_symlink() and len(old.name)==64:
        for f in ("fullchain.pem","privkey.pem"):
            (old/f).unlink(missing_ok=True)
        old.rmdir()
