"""CDN requests through fixed endpoints. Only apply a reviewed DNS change."""
import hashlib
import json
import re
import time

from adapters import Failure, check, cdn_providers

TYPES={'A','AAAA','CNAME','TXT'}


def token_value(provider,value):
    prefix='Apikey' if provider=='ArvanCloud' else 'Bearer'
    return re.sub('^'+prefix+r'\s+', '', value.strip(),flags=re.I)


def public_record(row,arvan=False):
    result={k:row.get(k) for k in ('id','type','name','content','ttl','proxied')}
    result['readonly']=bool(row.get('readonly') or (row['type'] not in TYPES and not (arvan and row['type']=='ANAME')))
    return result


def request(provider,token,op,deadline=None):
    check(provider in cdn_providers and isinstance(op,dict))
    cmd=op['cmd']
    check(cmd in ('zones','records','review','apply'))
    client=cdn_providers[provider](token)
    client.deadline=deadline
    arvan=provider=='ArvanCloud'
    if cmd=='zones':
        rows=client.zones() if arvan else client.pages('zones')
        return [dict(id=r['id'],name=r['name']) for r in rows]
    zone=op['zone']
    if arvan:
        client.path(zone)
    else:
        check(re.fullmatch('[a-f0-9]{32}',zone))
    def records():
        return client.records(zone) if arvan else client.pages('zones/'+zone+'/dns_records')
    if cmd=='records':
        return [public_record(r,arvan) for r in records()]
    rid,record=op['rid'],op['record']
    check(isinstance(rid,str) and (record is None or isinstance(record,dict) and bool(record)))
    check(rid or record)
    domain=zone if arvan else client.send('zones/'+zone)['result']['name']
    if record:
        name=record['name'].lower()
        check(name==domain.lower() or name.endswith('.'+domain.lower()))
    # Include existing records of the same name when adding to an RRset.
    siblings=[] if rid else [r for r in records() if r['name'].lower()==name]
    siblings.sort(key=lambda r:str(r['id']))
    review={}
    def approve(change):
        old=change['old']
        if old:
            visible=public_record(client.normalize(zone,old) if arvan else old,arvan)
            check(not visible['readonly'])
        else:
            visible=None
        raw=json.dumps([domain,change,siblings],sort_keys=True).encode()
        digest=hashlib.sha256(raw).hexdigest()
        review.update(domain=domain,old=visible,new=record,digest=digest)
        if cmd=='review':
            return False
        if op.get('digest')!=digest:
            raise Failure('cdnChanged')
        if deadline and time.monotonic()>=deadline:
            raise Failure('remote')
        return True
    client.change(zone,rid,record,approve)
    return review if cmd=='review' else dict(applied=True)


def dispatch(db,bridge,provider,token,account,op,data,confirm):
    import secrets
    from provider_bridge import fetch
    if not bridge:
        raise Failure('offline')
    payload=dict(cmd=op)
    if op!='zones':
        payload['zone']=data['zone']
    if op!='dns':
        db.commit()
        return fetch(bridge,provider,token,payload)
    payload.update(cmd='review',rid=data['rid'],record=data['record'])
    check(len(json.dumps(payload))<=24000)
    ticket='cdn:'+account
    if data.get('confirm'):
        row=db.execute('select v from config where k=?',(ticket,)).fetchone()
        if not row:
            raise Failure('cdnChanged')
        stamp=json.loads(row[0])
        if stamp['expires']<=time.time():
            raise Failure('cdnChanged')
        confirm([account,provider,payload,stamp])
        db.execute('delete from config where k=?',(ticket,))
        db.commit()
        return fetch(bridge,provider,token,dict(payload,cmd='apply',digest=stamp['digest']))
    db.commit()
    preview=fetch(bridge,provider,token,payload)
    stamp=dict(expires=int(time.time())+180,nonce=secrets.token_hex(16),digest=preview.pop('digest'))
    db.execute('insert or replace into config values(?,?)',(ticket,json.dumps(stamp)))
    confirm([account,provider,payload,stamp])
    return dict(preview,live=True,provider=provider)
