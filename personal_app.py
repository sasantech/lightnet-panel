"""Private, network-free application for the personal deployment only."""
import os
import json
import secrets

from flask import request, session

import adapters
from app import app, connect

app.config.update(SESSION_COOKIE_NAME="__Host-lightnet", SESSION_COOKIE_SECURE=True,
                  SESSION_COOKIE_HTTPONLY=True, SESSION_REFRESH_EACH_REQUEST=False)
ZONE = "1" * 32




class LocalDNS(adapters.DNS):
    def __init__(self, account):
        self.rows = account.setdefault("records", {})

    def pages(self, path):
        if path == "zones":
            return [dict(id=ZONE, name="example.test")]
        adapters.check(path == f"zones/{ZONE}/dns_records")
        return [dict(v,id=k) for k,v in self.rows.items()]

    def send(self, path, method="GET", body=None):
        adapters.check(path.startswith(f"zones/{ZONE}/dns_records"))
        key = path.split("/")[-1]
        if method == "GET":
            return {"result":dict(self.rows[key],id=key)}
        if method == "DELETE":
            del self.rows[key]
        else:
            self.rows[secrets.token_hex(16) if method == "POST" else key] = body


app.config["LOCAL_DNS"] = LocalDNS
app.config["PROVIDER_SOCKET"] = os.getenv("LIGHTNET_PROVIDER_SOCKET")
app.config["CDN_ENABLED"] = bool(app.config["PROVIDER_SOCKET"] and os.getenv("LIGHTNET_CDN")=="1")


@app.before_request
def restrict():
    if request.blueprint=="lightnet_agent":
        return
    if request.path in ("/", "/static/panel.js", "/static/style.css", "/static/lightnet.svg", "/api/login"):
        return
    if not session.get("admin"):
        return {"error":"login"},401
    payload = request.get_json(silent=True)
    if isinstance(payload, dict) and payload.get("token"):
        if not (app.config["PROVIDER_SOCKET"] and request.path=="/api/account"
                and (payload.get("provider") in adapters.providers or
                     (app.config["CDN_ENABLED"] and payload.get("provider") in adapters.cdn_providers
                      and payload.get("cdnLive") is True))):
            return {"error":"offline"},403


# Only the web service owns monitoring, never a setup or recovery CLI process.
if app.config['SSH_ENABLED'] and not os.getenv('FLASK_RUN_FROM_CLI'):
    if os.getenv('LIGHTNET_AGENT_GATEWAY')=='1':
        import agent_gateway
        app.extensions['agent_gateway']=agent_gateway.start(connect)
    from live_status import LiveStatus
    app.extensions['live_status']=LiveStatus(app.config['DATA'],connect).start()
