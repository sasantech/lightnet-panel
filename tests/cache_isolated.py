"""Run in the offline benchmark container with an empty HOME and panel assets."""
import os
from collections import Counter
from pathlib import Path
import runpy
import links

cache=Path.home()/'.lightnet-test-engines'
assert not cache.exists()
calls=Counter()
def track(fn):
    def read(name):
        calls[name]+=1
        return fn(name)
    return read
links.engine_bytes=track(links.engine_bytes)
links.helper_bytes=track(links.helper_bytes)
def run(tls_ready=False):
    runpy.run_path(str(Path(__file__).with_name('bench_isolated.py')),init_globals={'tls_ready':tls_ready})
    print('Transfers:',dict(calls),flush=True)
run()
assert calls==Counter(['backpack','sing-box','libcronet.so','naive','xray'])
calls.clear()
run(True)
assert not calls
assert set(os.listdir(cache))=={'backpack','sing-box','libcronet.so','naive','xray'}
