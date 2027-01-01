"""Build the fixed local tunnel controller. Never take programs from an RPC."""
import ast
import hashlib
import json
from pathlib import Path
import zipfile

root=Path(__file__).resolve().parents[1]
service=root/'benchmark/service'

def constant(module,name):
    tree=ast.parse((root/module).read_text())
    for node in tree.body:
        if isinstance(node,ast.Assign) and getattr(node.targets[0],'id',None)==name:
            return ast.literal_eval(node.value)
    raise ValueError(name)

with zipfile.ZipFile(root/'agent/controller.pyz','w') as archive:
    def add(name,data):
        archive.writestr(zipfile.ZipInfo(name),data,compress_type=zipfile.ZIP_DEFLATED)
    add('__main__.py',(root/'agent/controller.py').read_bytes())
    add('engine_install.py',(root/'engine_install.py').read_bytes())
    add('cleanup.py',(root/'tunnel_cleanup.py').read_bytes())
    add('control.py',(service/'control.py').read_bytes())
    for dest,source,key in [('watch','topology.py','WATCH'),('recover','tunnel_recovery.py','START'),('logs','tunnel_logs.py','_READER')]:
        add(dest+'.py',constant(source,key))
    pins=constant('bench_worker.py','ENGINES')
    pins.update({k:v[1] for k,v in constant('bp_assets.py','HELPERS').items()})
    for path in [*service.glob('*.service'),*(service/n for n in ('native.py','control.py','backpack_exec.py'))]:
        pins[path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
    add('pins.py','PINS='+repr(dict(sorted(pins.items()))))

# Ship these three assets from this same image so the panel can pin the
# installer, which in turn pins the two platform-specific downloads.
agent=root/'agent'
version=next(line.split('"')[1] for line in (agent/'main.go').read_text().splitlines() if line.startswith('const version = '))
base=f'https://github.com/sasantech/lightnet-panel/releases/download/v{version}'
script=(agent/'install.sh').read_text().replace('@SOURCE@',base)
for marker,name in [('@SHA256@','lightnet-agent'),('@CONTROLLER@','controller.pyz')]:
    script=script.replace(marker,hashlib.sha256((agent/name).read_bytes()).hexdigest())
(agent/'github-install.sh').write_text(script)
(agent/'release.json').write_text(json.dumps(dict(base=base,sha=hashlib.sha256(script.encode()).hexdigest())))
