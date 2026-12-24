from dataclasses import dataclass
from typing import Callable
import ipaddress as ip
import re
import time
from urllib.parse import urlsplit

import requests


class Failure(Exception):
    pass


def check(ok):
    if not ok:
        raise Failure("invalid")


def endpoint(url):
    u = urlsplit(url)
    check(u.scheme == "https" and u.hostname and not u.username and not u.password
          and not u.path and not u.query and not u.fragment and u.port != 0)
    return url


def call(url, token, method="GET", body=None, optional=False, scheme="Bearer", check_absent=False, **params):
    if not token:
        raise Failure("missing")
    try:
        headers={"Authorization":scheme+" "+token}
        if url.startswith("https://www.doprax.com/api/"):
            headers={"X-API-Key":token}
        elif url.startswith("https://api.manageit.dev/api/"):
            headers["Accept"]="application/json"
        r = requests.request(method, url, params=params, json=body, timeout=6,
                             allow_redirects=False, headers=headers)
        if check_absent and r.status_code == 404:
            return True
        if optional and r.status_code == 404:
            return None
        if r.status_code in (401,403):
            raise Failure("credentials")
        if r.status_code == 429:
            raise Failure("rate")
        if method!='GET' and 400<=r.status_code<500 and urlsplit(url).hostname in {urlsplit(spec.url).hostname for spec in providers.values()}:
            raise Failure("cloudRejected")
        if method!='GET' and 400<=r.status_code<500 and urlsplit(url).hostname in ('api.cloudflare.com','napi.arvancloud.ir'):
            raise Failure('cdnRejected')
        if not 200 <= r.status_code < 300:
            raise Failure("remote")
        if check_absent:
            return False
        return r.json() if r.content else {}
    except requests.RequestException:
        raise Failure("remote") from None


def hetzner(row, countries):
    dc = row.get("datacenter") or {}
    loc = row.get("location") or dc["location"]
    return (dc.get("name") or loc["name"], loc["country"],
            (row["public_net"].get("ipv4") or {}).get("ip", ""))


def digitalocean(row, countries):
    region = row["region"]["slug"]
    addresses = row["networks"]
    addr = next((x["ip_address"] for family in ("v4", "v6")
                 for x in addresses.get(family, []) if x["type"] == "public"), "")
    return region, regions.get(region[:3], ""), addr


def linode(row, countries):
    region = row["region"]
    return region, countries.get(region, ""), next(iter(row["ipv4"]), "")


def linode_countries(token, deadline=None):
    countries = {}
    for page in range(1, 101):
        if deadline and time.monotonic()>deadline:
            raise Failure("remote")
        response = call("https://api.linode.com/v4/regions", token, page=page, page_size=100)
        for region in response["data"]:
            countries[region["id"]] = region["country"].upper()
        if page >= response.get("pages", 1):
            return countries
    raise Failure("remote")


regions = dict(zip("nyc sfo ams sgp lon fra tor blr syd atl ric mkc mem".split(),
                   "US US NL SG GB DE CA IN AU US US US US".split()))


@dataclass(frozen=True)
class Provider:
    url: str
    collection: str
    normalize: Callable
    more: Callable
    size_key: str = "per_page"
    countries: Callable | None = None



@dataclass(frozen=True)
class VMProvider:
    url: str


providers = {
    "Hetzner": Provider("https://api.hetzner.cloud/v1/servers", "servers", hetzner,
                         lambda r, p: r["meta"]["pagination"]["next_page"]),
    "DigitalOcean": Provider("https://api.digitalocean.com/v2/droplets", "droplets", digitalocean,
                              lambda r, p: r.get("links", {}).get("pages", {}).get("next")),
    "Linode": Provider("https://api.linode.com/v4/linode/instances", "data", linode,
                       lambda r, p: p < r["pages"], "page_size", linode_countries),
    "ManageIt": VMProvider("https://api.manageit.dev/api/v1"),
    "Doprax": VMProvider("https://www.doprax.com/api"),
}


def capacity(provider,row):
    if provider=="Hetzner":
        spec=row.get("server_type") or {}
        return dict(vcpus=spec.get("cores"),ramGB=spec.get("memory"),diskGB=spec.get("disk"))
    spec=row.get("specs",{}) if provider=="Linode" else row
    disk=spec.get("disk")
    return dict(vcpus=spec.get("vcpus"),ramGB=spec.get("memory")/1024 if spec.get("memory") else None,
                diskGB=disk/1024 if disk and provider=="Linode" else disk)


def inventory(provider, token, deadline=None):
    spec = providers[provider]
    if isinstance(spec,VMProvider):
        import vm_cloud
        return vm_cloud.request(provider,token,dict(cmd='machines'),deadline)
    countries = spec.countries(token,deadline) if spec.countries else {}
    result = {}
    for page in range(1, 101):
        if deadline and time.monotonic()>deadline:
            raise Failure("remote")
        # Only send credentials to the fixed provider endpoint, never a response URL.
        data = call(spec.url, token, page=page, **{spec.size_key: 50})
        for row in data[spec.collection]:
            region, country, address = spec.normalize(row, countries)
            location=(row.get("location") or (row.get("datacenter") or {}).get("location") or {}).get("name") if provider=="Hetzner" else None
            check(str(row["id"]).isdigit())
            result[str(row["id"])] = dict(name=row.get("name") or row.get("label"), region=region,
                country=country.upper(), cloudRegion=location or region, arch=(row.get("server_type") or {}).get("architecture"),
                address=address, status=row["status"], provider=provider, **capacity(provider,row))
        if not spec.more(data, page):
            return result
    raise Failure("remote")


class DNS:
    root = "https://api.cloudflare.com/client/v4/"

    deadline=None

    def __init__(self, token):
        self.token = token

    def check_time(self):
        if self.deadline and time.monotonic()>=self.deadline:
            raise Failure("remote")

    def send(self, path, *args, **kw):
        self.check_time()
        result = call(self.root + path, self.token, *args, **kw)
        if not result["success"]:
            raise Failure("remote")
        return result

    def pages(self, path):
        out = []
        for n in range(1, 101):
            data = self.send(path, page=n, per_page=50)
            out.extend(data["result"])
            if n >= data["result_info"]["total_pages"]:
                return out
        raise Failure("remote")

    @staticmethod
    def validate(record, arvan=False):
        if record:
            kind, value = record["type"], record["content"]
            check(kind in ("A", "AAAA", "CNAME", "TXT") or (arvan and kind=="ANAME"))
            check(isinstance(value,str) and 0 < len(value) <= 2048)
            check(record["ttl"] == 1 or 60 <= record["ttl"] <= 86400)
            check(type(record["proxied"]) is bool and
                  (not record["proxied"] or (kind != "TXT" and (arvan or record["ttl"] == 1))))
            names=[record["name"]]
            if kind in ("CNAME","ANAME"):
                names.append(value.removesuffix(".") if arvan else value)
            for name in names:
                check(len(name) <= 253 and all(re.fullmatch(r"[a-zA-Z0-9_](?:[a-zA-Z0-9_-]{0,61}[a-zA-Z0-9_])?", s)
                                              for s in name.split(".")))
            if kind in ("A", "AAAA"):
                check(ip.ip_address(value).version == (4 if kind == "A" else 6))
            check(set(record) == {"type", "content", "ttl", "proxied", "name"})

    def change(self, zone, rid, record, confirm):
        check(re.fullmatch("[a-f0-9]{32}", zone) and (not rid or re.fullmatch("[a-f0-9]{32}", rid)))
        path = f"zones/{zone}/dns_records" + ("/" + rid if rid else "")
        old = self.send(path)["result"] if rid else None
        check(record or old)
        self.validate(record)
        preview = dict(zone=zone, old=old, new=record)
        if confirm(preview):
            self.send(path, "DELETE" if not record else "PATCH" if rid else "POST", record)
            return {}
        return preview


class ArvanDNS(DNS):
    root = "https://napi.arvancloud.ir/cdn/4.0/domains"

    def send(self, path, *args, **kw):
        self.check_time()
        key = re.sub(r"^apikey\s+", "", self.token or "", flags=re.I)
        return call(self.root + path, key, *args, scheme="Apikey", **kw)

    @staticmethod
    def path(zone):
        check(len(zone)<=253 and re.fullmatch(r"[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+",zone))
        return f"/{zone}/dns-records"

    def rows(self, path):
        for page in range(1,101):
            data = self.send(path,page=page,per_page=50)
            yield from data["data"]
            if page >= int(data.get("meta",{}).get("last_page",1)):
                return
        raise Failure("remote")

    def zones(self):
        return [dict(id=r["domain"],name=r["domain"]) for r in self.rows("")]

    value_fields={"CNAME":"host","ANAME":"location","TXT":"text","NS":"host"}

    @classmethod
    def normalize(cls,zone,r):
        name,kind,value = r["name"],r["type"].upper(),r["value"]
        full = zone if name in ("@",zone,"") else name if name.endswith("."+zone) else name+"."+zone
        content=None
        editable=False
        if kind in ("A","AAAA") and isinstance(value,list):
            addresses=[v.get("ip") for v in value if isinstance(v,dict) and isinstance(v.get("ip"),str)]
            content=", ".join(addresses)
            editable=len(value)==len(addresses)==1
        elif kind in cls.value_fields and isinstance(value,dict):
            content=value.get(cls.value_fields[kind])
            editable=kind!="NS" and isinstance(content,str)
        return dict(id=str(r["id"]),name=full,type=kind,content=content or str(value),
                    ttl=r.get("ttl"),proxied=bool(r.get("cloud")),
                    readonly=bool(r.get("is_protected")) or not editable or not content)

    def records(self,zone):
        return [self.normalize(zone,r) for r in self.rows(self.path(zone))]

    def change(self,zone,rid,record,confirm):
        path = self.path(zone)
        old = None
        if rid:
            check(re.fullmatch(r"[a-zA-Z0-9-]{1,64}",rid))
            old = next((r for r in self.rows(path) if str(r["id"])==rid),None)
            check(old and not self.normalize(zone,old)["readonly"])
            path += "/"+rid
        check(record or old)
        body = None
        if record:
            self.validate(record,arvan=True)
            kind,name,value = record["type"],record["name"],record["content"]
            check(not old or old["type"].upper()==kind)
            check(record["ttl"]>=60 and (name==zone or name.endswith("."+zone)))
            if kind in ("A","AAAA"):
                values = [dict(old["value"][0] if old else {},ip=value)]
            else:
                values = dict(old["value"]) if old else {}
                values[self.value_fields[kind]]=value
                if not old and kind in ("CNAME","ANAME"):
                    values["host_header"]="source"
            body = dict(type=kind,name="@" if name==zone else name[:-len(zone)-1],
                        value=values,ttl=record["ttl"],cloud=record["proxied"])
            for field in ("upstream_https","ip_filter_mode"):
                if old and field in old:
                    body[field]=old[field]
        preview = dict(zone=zone,old=old,new=body)
        if confirm(preview):
            self.send(path,"DELETE" if not record else "PUT" if rid else "POST",body)
            return {}
        return preview


cdn_providers = {"Cloudflare": DNS, "ArvanCloud": ArvanDNS}


class Backhaul:
    def plans(self, a, b, cfg):
        # Never silently run a saved profile as plain TCP.
        check(cfg.get("transport","tcp")=="tcp")
        check(1024 <= cfg["forward"] <= 65535 and cfg["forward"] != cfg["port"])
        return [dict(server=dict(bind_addr=f'{a["address"]}:{cfg["port"]}', transport="tcp",
                                 ports=[f'127.0.0.1:{cfg["forward"]}={cfg["forward"]}'])),
                dict(client=dict(remote_addr=f'{a["address"]}:{cfg["port"]}', transport="tcp"))]


def plans(servers, cfg):
    a, b = [servers[cfg[k]] for k in ("source", "destination")]
    check(a["address"] != b["address"] and 1024 <= cfg["port"] <= 65535)
    for s in (a, b):
        ip.IPv4Address(s["address"])
        endpoint(s["agent"])
        check(s["status"] != "stale")
    check(a["agent"] != b["agent"])
    check(cfg["kind"] == "Backhaul")
    return Backhaul().plans(a, b, cfg)


def operate(t, servers, tokens, action):
    check(action in ("start", "stop", "check"))
    ids = [t["source"], t["destination"]]
    configs = plans(servers, t) if action == "start" else [None, None]
    def run(i, op):
        url = endpoint(servers[ids[i]]["agent"]) + "/v1/tunnels/" + t["id"]
        return call(url, tokens.get(ids[i]), {"start":"PUT","stop":"DELETE","check":"GET"}[op],
                    dict(kind=t["kind"], config=configs[i]) if op == "start" else None, optional=True)
    t.update(checked=int(time.time()), error="", status="unknown")
    attempted = []
    try:
        states = []
        for i in range(2):
            attempted.append(i)
            response = run(i, action)
            states.append((response or {}).get("status", "stopped" if response is None or action == "stop" else "unknown"))
            if action == "start" and states[-1] not in ("running", "connecting"):
                raise Failure("remote")
        t["status"] = states[0] if states[0] == states[1] else "partial"
    except Exception:
        t["error"] = "remote"
        if action == "start":
            t["status"] = "stopped"
            for i in reversed(attempted):
                try:
                    run(i, "stop")
                except Exception:
                    t.update(status="unknown", error="rollback")
        raise Failure(t["error"]) from None
