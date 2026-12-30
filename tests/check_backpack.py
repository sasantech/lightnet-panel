"""Offline v2.1.0 check only. No interface, socket or service is started."""
from pathlib import Path
import subprocess,sys,tempfile
import links,inventory,engine_install
binary=Path(sys.argv[1]).resolve()
assert engine_install.digest(binary.read_bytes())==links.ENGINES['backpack']
catalog=inventory.TUNNEL_CATALOG['Backpack']
for mode in list(inventory.TRIAL_MODES['backpack'])+catalog['activeOnly']+['direct-'+k for k in catalog['ipx']]:
    label=mode
    addresses=['192.0.2.1','192.0.2.2'] if mode!='direct-ip6gre' else ['2001:db8::1','2001:db8::2']
    hosts={str(i):dict(address=a) for i,a in enumerate(addresses)}
    data=dict(kind='Backpack',source='0',visionDomain='site.example',destination='1',transport=mode,port=46123,portForward='8100=8111')
    if mode.startswith('direct-'):
        mode=mode[7:]
        data.update(transport='tun',ipxProfile=mode,mtu=1360)
        if mode=='sit':
            data.update(tunLocal='fd00::1',tunRemote='fd00::2')
    for preset in ('auto','balance','turbo','aggressive'):
        data['performance']=preset
        cfg=inventory.profile(data,hosts)
        for files in links.credentials(cfg,addresses,'a'*24):
            with tempfile.TemporaryDirectory() as d:
                config=Path(d)/'backpack.toml'
                config.touch(mode=0o600)
                for name in ("ca.crt","host.crt","host.key"):
                    if name in files:
                        (Path(d)/name).write_text(files[name])
                config.write_text(files['backpack.toml'].replace('@BIN@',str(Path(sys.argv[2]).resolve())).replace('@CRED@',d+'/'))
                result=subprocess.run([binary,'check','-c',config],cwd=d,capture_output=True,timeout=8)
                if result.returncode:
                    raise RuntimeError(mode+' '+preset+' failed configuration validation')
        print(label,preset,'OK',flush=True)
