"""Run exclusively inside tests/compose.yaml with disposable storage."""
import base64
import json
import os
import re
import secrets
import sqlite3
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import requests

url = "http://127.0.0.1:8000"
groups = ("settings", "servers", "tunnels", "notes", "accounts")


@contextmanager
def installation(name, password, fresh=True):
    path = Path("/data") / name
    env = dict(os.environ, DATA=str(path))
    if fresh:
        path.mkdir()
        assert not list(path.iterdir())
        subprocess.run(["flask", "--app", "app", "setup"], env=env, check=True,
                       input=(password+"\n")*2, text=True, capture_output=True)
    proc = subprocess.Popen(["gunicorn", "--threads=6", "--worker-class=gthread", "--no-control-socket", "--graceful-timeout=5", "-b", "127.0.0.1:8000", "app:app"], env=env)
    try:
        session = requests.Session()
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError("Gunicorn exited before becoming ready")
            try:
                if session.get(url+"/health", timeout=4).ok:
                    break
            except (requests.ConnectionError, requests.Timeout):
                time.sleep(.1)
        else:
            raise RuntimeError("health check failed")

        def post(op, expected=200, **payload):
            page = session.get(url+"/", timeout=5).text
            csrf = re.search('name="csrf" content="([^"]+)"', page)[1]
            response = session.post(url+"/api/"+op, headers={"X-CSRF":csrf}, json=payload, timeout=10)
            assert response.status_code == expected, (op,response.status_code)
            return response.json()

        post("login",username="admin",password=password)
        if fresh:
            empty = post("state")["data"]
            assert all(empty[k] == {} for k in groups)
            print(name, "empty database, setup, health and login passed")
        yield post
    finally:
        session.close()
        proc.terminate()
        try:
            proc.wait(timeout=12)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise


source, target, key = [secrets.token_urlsafe() for _ in range(3)]
with installation("source", source) as post:
    post("settings",title="نمونه",language="fa")
    post("account",label="Existing DNS",provider="Cloudflare")
    for i in (1,2):
        post("server",label=f"Site {i}",country="DE",region="demo",address=f"192.0.2.{i}",
             agent=f"https://site{i}.invalid",publicKey=base64.b64encode(bytes([i])*32).decode())
    data = post("state")["data"]
    servers = list(data["servers"])
    note = post("note",text="initial",servers=servers)["data"]["id"]
    text = "  یادداشت آزمایشی\nSecond line 🔗\n "
    post("note",id=note,text=text,title="Guide",revision=post("state")["data"]["notes"][note]["revision"])
    post("note",text=text,servers=["missing"],expected=400)
    for kind in ("Backpack","Backhaul","Lightnet"):
        cfg = dict(source=servers[0],destination=servers[1],kind=kind,port=51820,
                   forward=8080,sourceNet="10.1.0.0/24",destinationNet="10.2.0.0/24")
        if kind == "Lightnet":
            cfg.update(transport="tun",tunLocal="10.77.1.1",tunRemote="10.77.1.2",mtu=1370)
        if kind == "Backhaul":
            cfg["transport"] = "xtcpmux"
        post("tunnel",confirm=post("tunnel",**cfg)["confirm"],**cfg)
    for ipx in ('udp','gre','ipip','bip','icmp'):
        data=dict(cfg,ipxProfile=ipx)
        post("tunnel",confirm=post("tunnel",**data)["confirm"],**data)
    data=dict(cfg,kind='Backpack',transport='wsmux',target=9090)
    post('tunnel',confirm=post('tunnel',**data)['confirm'],**data)
    data=dict(cfg,kind='Lightnet',transport='ws-smux',portForward='8080,8081=9090,9000-9003',direction='reverse')
    post('tunnel',confirm=post('tunnel',**data)['confirm'],**data)
    # Seed running metadata only. Never invoke a tunnel operation.
    with sqlite3.connect("/data/source/light.db") as db:
        state = json.loads(db.execute("select v from config where k='state'").fetchone()[0])
        # Legacy LN01 payload fields, including a hidden user reference.
        state["users"]["old"] = dict(name="Legacy",node="prior",sampleBytes=51)
        state["nodes"]["prior"] = dict(label="Original")
        state["notes"][note]["users"] = ["old"]
        for server in state["servers"].values():
            server["sshChecked"] = 123
        for tunnel in state["tunnels"].values():
            tunnel.update(status="running",checked=123,error="fixture")
        db.execute("update config set v=? where k='state'",(json.dumps(state),))
    post("note",id=note,action="pin",revision=post("state")["data"]["notes"][note]["revision"])
    state["notes"][note]["pinned"]=True
    original = post("state")["data"]
    assert len(original["tunnels"]) == 10
    assert any(v.get("transport") == "xtcpmux" for v in original["tunnels"].values())
    archive = post("export",password=key)["data"]["file"]
    print("sample export passed")

def verify(post):
    result = post("state")["data"]
    with sqlite3.connect("/data/target/light.db") as db:
        raw = json.loads(db.execute("select v from config where k='state'").fetchone()[0])
        for group in ("users","nodes","notes","accounts"):
            assert raw[group] == state[group],group
    assert "users" not in result and "nodes" not in result
    for group in ("settings","accounts","notes"):
        assert original[group] == result[group], group
    restored_note=result["notes"][note]
    assert restored_note["text"]==text and restored_note["servers"]==servers
    assert restored_note["title"]=="Guide" and restored_note["pinned"] and "users" not in restored_note
    assert all(k in result["servers"] for k in servers)
    expected_servers = {k:dict(v,status="stale",sshSaved=False) for k,v in original["servers"].items()}
    for server in expected_servers.values():
        assert server.pop("sshChecked") == 123
    assert result["servers"] == expected_servers
    assert result["tunnels"] == {k:dict(v,status="stopped",checked=None,error="")
                                 for k,v in original["tunnels"].items()}
    print("users, settings, nodes, inventory, note text and links, ten stopped tunnel definitions passed")

with installation("target", target) as post:
    raw = bytearray(base64.b64decode(archive))
    raw[-1] ^= 1
    post("restore",password=key,file=base64.b64encode(raw).decode(),expected=400)
    post("restore",password=target,file=archive,expected=400)
    preview = post("restore",password=key,file=archive)
    assert preview["data"] == {k:len(v) for k,v in state.items()}
    assert all(not post("state")["data"][k] for k in groups)
    print("tamper rejection, wrong key and non-mutating preview passed")
    post("restore",password=key,file=archive,confirm=preview["confirm"])
    verify(post)
with installation("target", target, fresh=False) as post:
    verify(post)
    print("restart passed")
