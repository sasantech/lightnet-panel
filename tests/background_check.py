"""Run in an isolated container with a disposable DATA folder and no external network."""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import tempfile
import time
from unittest.mock import patch

def run():
    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(DATA=folder,LIGHTNET_SSH='1')
        import app
        import inventory
        from ssh_fixture import Echo
        password=secrets.token_urlsafe()
        peer=Echo(password)
        token=inventory.vault(folder).encrypt(json.dumps(dict(identity=['example.test',22,'tester'],
            password=password,pin='SHA256:'+base64.b64encode(hashlib.sha256(peer.key.asbytes()).digest()).decode().rstrip('='))).encode()).decode()
        with app.connect() as db:
            state=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
            state['servers']['one']=dict(address='example.test',sshPort=22,sshUser='tester',sshChecked=123)
            db.executemany("update config set v=? where k=?",[(json.dumps(state),'state'),(json.dumps({'ssh:one':token}),'tokens')])
        with patch('server_access.target',return_value=peer.endpoint):
            import personal_app
            live=personal_app.app.extensions['live_status']
            start=time.monotonic()
            while time.monotonic()-start<14:
                if peer.measurements>=2 and live.view()['servers'].get('one',{}).get('uptime')==90121:
                    break
                time.sleep(.25)
            assert peer.measurements>=2 and peer.logins==1
            assert live.view()['servers']['one']['uptime']==90121
            import subprocess,sys
            subprocess.run([sys.executable,'-c',"""import personal_app
live=personal_app.app.extensions['live_status']
assert live.view()['servers']['one']['status']=='online'
print('New process restored cached online status')"""],check=True,timeout=6)
            assert password not in Path(live.path).read_text()
            print('No browser: two frames, one SSH session, elapsed',round(time.monotonic()-start,1))

if __name__=='__main__':
    run()
