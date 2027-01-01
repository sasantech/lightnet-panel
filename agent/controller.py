"""Socket-activated controller. Only local modules and pinned release files."""
import os
import re
import runpy
import sys

# Python -I excludes the working directory. Load only the root-owned archive.
sys.path.insert(0,sys.argv[0])
from pins import PINS

def serve():
    # Keep module framing distinct from its buffered input.
    request=bytearray()
    while len(request)<128:
        b=os.read(0,1)
        if b==b'\n':
            break
        if not b:
            return
        request.extend(b)
    else:
        return
    op,_,unit=request.decode('ascii').partition(' ')
    os.umask(0o077)
    if op=='logs':
        if not re.fullmatch(r'lightnet-(link|native|tun|backpack|bpnet|bpraw|bpl3)@[a-f0-9]{24}\.service',unit):
            return
        sys.argv.append(unit)
    elif unit:
        return
    if op=='engine':
        import engine_install
        print(engine_install.main(PINS),flush=True)
    elif op in ('control','cleanup','watch','recover','logs'):
        runpy.run_module(op,run_name='__main__')

if __name__=='__main__':
    try:
        serve()
    except Exception:
        print('serviceFailed',flush=True)
