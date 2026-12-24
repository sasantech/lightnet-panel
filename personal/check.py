import re
import secrets
import subprocess
import requests
import time
from pathlib import Path

assert not Path("/sys/class/net/eth0").exists()
url="https://127.0.0.1:8443"
client=requests.Session()
client.verify="/test-cert/current/fullchain.pem"
for _ in range(25):
    try:
        index=client.get(url+"/",timeout=3)
        break
    except requests.ConnectionError:
        time.sleep(.2)
assert index.status_code==200 and 'id="login"' in index.text and 'id="notes"' not in index.text
assert "Secure" in index.headers["Set-Cookie"] and "HttpOnly" in index.headers["Set-Cookie"]
assert client.get(url+"/static/workspace.js").status_code==401
assert client.get(url+"/health").status_code==404

def post(op,expected=200,**body):
    time.sleep(.18)
    csrf=re.search('name="csrf" content="([^"]+)"',client.get(url+"/",timeout=4).text)[1]
    result=client.post(url+"/api/"+op,json=body,headers={"X-CSRF":csrf},timeout=5)
    assert result.status_code==expected,(op,result.status_code)
    if expected==200:
        return result.json()

for op in "state user settings export restore server note account zones records dns tunnel start stop node sync import setup register".split():
    post(op,401)
print("HTTPS, secure cookies, guest restrictions and hidden health passed")
password=secrets.token_urlsafe(32)
args=["flask","--app","personal_app","setup"]
for code in (0,1):
    setup=subprocess.run(args,input=(password+"\n")*2,text=True,capture_output=True)
    assert setup.returncode==code
post("login",username="admin",password=password)
assert 'id="notes"' in client.get(url+"/").text
assert client.get(url+"/static/workspace.js").status_code==200
assert client.post(url+"/api/state",json={}).status_code==403
for op in ("user","node","sync","start"):
    post(op,404)
assert not post("state")["data"]["servers"]
post("logout")
post("state",401)
post("login",username="admin",password=password)
print("Clean inventory, setup, sign-in, CSRF, logout and re-login passed")
