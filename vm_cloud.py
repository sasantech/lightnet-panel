"""ManageIt and Doprax adapters. Provider credentials never leave fixed API origins."""
import ipaddress
import re
import secrets
import time

import pycountry

import adapters
from adapters import Failure, check

MANAGE='ManageIt'
DOPRAX='Doprax'
COMMON={'machines','catalog','create','delete','absent','reboot','powerOn','shutdown','copies','snapshot'}
SUPPORTED={MANAGE:COMMON|{'resize','rebuild'},DOPRAX:COMMON}


def slug(value):
    check(isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,128}',value))
    return value


def server_id(provider,value):
    check(isinstance(value,str))
    if provider==MANAGE:
        check(value.count('.')==1)
        for part in value.split('.'):
            slug(part)
    else:
        check(re.fullmatch(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}',value))
    return value


def rows(response,*keys):
    value=response.get('data',response) if isinstance(response,dict) else response
    if isinstance(value,dict):
        value=next((value[k] for k in keys if k in value),None)
    if not isinstance(value,list):
        raise Failure('remote')
    return value


def manage_rows(response,key):
    value=response.get('data',response) if isinstance(response,dict) else response
    if isinstance(value,dict):
        value=value.get(key,value)
    if isinstance(value,dict) and all(str(k).isdigit() and isinstance(v,dict)
                                      and 'id' in v for k,v in value.items()):
        return list(value.values())
    return rows(value,key)


def manage_capacity(spec):
    result=capacity(spec)
    result['vcpus']=result['vcpus'] or spec.get('vcpu')
    result['diskGB']=result['diskGB'] or spec.get('disk')
    if not result['ramGB'] and isinstance(spec.get('ram'),(int,float)):
        result['ramGB']=spec['ram']/2**30
    return result


def country(location):
    if isinstance(location,dict):
        location=location.get('country_code') or location.get('country') or location.get('name')
    if not isinstance(location,str) or not location:
        return ''
    if location.upper()=='UK':
        return 'GB'
    try:
        return pycountry.countries.lookup(location).alpha_2
    except LookupError:
        return ''


def title(obj):
    if isinstance(obj,dict):
        return str(obj.get('name') or obj.get('title') or obj.get('code') or obj.get('id') or '')
    return str(obj or '')


def capacity(spec):
    return dict(vcpus=spec.get('vcpus') or spec.get('cpu') or spec.get('cores'),
                ramGB=spec.get('ram_gb') or spec.get('memory_gb'),
                diskGB=spec.get('disk_gb') or spec.get('storage_gb'))


def address(values):
    for value in values:
        try:
            ip=ipaddress.ip_address(value)
            if not (ip.is_loopback or ip.is_unspecified or ip.is_multicast or ip.is_link_local):
                return str(ip)
        except ValueError:
            continue
    return ''


def projects(call):
    return {slug(p.get('hash') or p['id']):p['name'] for p in rows(call('/projects'),'projects')}


def login_fields(user,password):
    if (isinstance(user,str) and 0<len(user.strip())<=128 and isinstance(password,str)
            and 0<len(password)<=2048 and password.strip() and not re.fullmatch(r'[*•]+',password.strip())):
        return dict(sshUser=user.strip(),sshPassword=password)
    return {}


def manage_inventory(call,selected=None):
    private={}
    result={}
    for project,label in projects(call).items():
        for vm in rows(call('/projects/'+project+'/servers'),'servers'):
            if vm.get('canceled'):
                continue
            rid=project+'.'+slug(vm.get('hash') or vm['id'])
            if selected and rid in selected:
                private[rid]=login_fields(vm.get('username'),vm.get('password'))
            ips=sorted(vm.get('ips') or [],key=lambda i:(':' in i['ip'],not i.get('is_primary')))
            loc=vm.get('location') or {}
            region=title(loc)
            result[rid]=dict(provider=MANAGE,name=vm['name'],project=label,
                region=region,cloudRegion=str(loc.get('id') or region) if isinstance(loc,dict) else region,
                country=country(loc),address=address(i['ip'] for i in ips),
                status=vm.get('real_status') or vm['status'],**manage_capacity(vm.get('specifications') or {}))
    return result if selected is None else (result,private)


def doprax_inventory(call,selected=None):
    private={}
    result={}
    for page in range(1,101):
        response=call('/v2/services/instances/list/',service_type='vm',page=page,page_size=50)
        for entry in rows(response,'services','instances','results','items'):
            vm=entry.get('service') or entry
            if vm.get('service_type','vm')!='vm' or vm.get('status') in ('deleted','terminated'):
                continue
            rid=server_id(DOPRAX,vm.get('service_id') or vm.get('id'))
            access=entry.get('access') or vm.get('access') or entry
            wanted=selected is not None and rid in selected
            if not (access.get('public_ipv4') or access.get('public_ipv6')):
                detail=call('/v2/services/instances/'+rid+'/')['data']
                check(detail['service']['service_id']==rid)
                vm={**vm,**detail['service']}
                access=detail.get('access') or {}
            elif wanted and not access.get('password'):
                # Extra detail access is optional and must not change the previewed inventory.
                try:
                    detail=call('/v2/services/instances/'+rid+'/')['data']
                except Failure:
                    detail={}
                if (detail.get('service') or {}).get('service_id')==rid:
                    access={**access,**{k:v for k,v in (detail.get('access') or {}).items() if k in ('username','password')}}
            if wanted:
                private[rid]=login_fields(access.get('username') or vm.get('username') or 'root',access.get('password'))
            loc=vm.get('location') or vm.get('region') or ''
            region=title(loc)
            result[rid]=dict(provider=DOPRAX,name=vm['name'],country=country(loc),
                region=region,cloudRegion=region,status=vm['status'],
                address=address([access.get('public_ipv4'),access.get('public_ipv6')]),
                **capacity(vm.get('specifications') or vm.get('product') or vm))
        meta=response.get('meta') or {}
        if not (meta.get('has_next') or page<int(meta.get('total_pages') or 1)
                or (response.get('pagination') or {}).get('next')):
            return result if selected is None else (result,private)
    raise Failure('remote')


def manage_rate(plan,*fields):
    for field in fields:
        value=plan.get(field)
        if isinstance(value,(int,float,str)) and re.fullmatch(r'(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:[.][0-9]+)?',str(value).strip()):
            return value.strip().replace(',','') if isinstance(value,str) else value
    return None


def catalog(provider,call):
    regions,countries,plans,images={},{},[],[]
    if provider==DOPRAX:
        # Doprax resolves names. Scope to ProVM, and use exact location codes.
        for p in rows(call('/v3/catalogue/plans/',service_type='vm',provider='provm'),'plans'):
            if p.get('service_type','vm')!='vm' or p.get('provider_code','provm')!='provm':
                continue
            for loc in p['locations']:
                code=slug(loc['code'])
                regions[code]=loc['name']
                countries[code]=country(loc)
                plans.append(dict(id=p['plan'],region=code,currency=p['currency'],monthly=p['monthly_price'],**capacity(p)))
        images.append(dict(id='default',name='Ubuntu (default)'))
        images.append(dict(id='ubuntu_24_04',name='Ubuntu 24.04'))
    else:
        for loc in manage_rows(call('/servers/locations'),'locations'):
            if loc.get('visible') is False:
                continue
            code=number(loc['id'])
            regions[code]=title(loc)
            countries[code]=country(loc)
            for p in manage_rows(call('/servers/plans/'+code),'plans'):
                if p.get('visible') is False:
                    continue
                plans.append(dict(id=number(p['id']),name=title(p),region=code,
                    currency=p.get('currency'),monthly=manage_rate(p,'monthly_price','price_per_month'),
                    hourly=manage_rate(p,'hourly_price','price_per_hour'),
                    **manage_capacity(p.get('specifications') or p.get('params') or p)))
        for image in rows(call('/servers/os_images'),'images','os_images'):
            if image.get('is_visible') is not False:
                images.append(dict(id=number(image['id']),name=title(image)))
    return dict(plans=plans,images=images,regions=regions,countries=countries,
                projects=projects(call) if provider==MANAGE else {})


def number(value):
    check(re.fullmatch('[1-9][0-9]{0,18}',str(value)))
    return str(value)


def request(provider,token,data,deadline=None):
    cmd=data['cmd']
    # Internal IPC only. Never include this command in the public READ / WRITES sets.
    internal=provider in (MANAGE,DOPRAX) and cmd=='manageImport'
    check(internal or cmd in SUPPORTED[provider])
    dop=provider==DOPRAX
    root=adapters.providers[provider].url
    def call(path,method='GET',body=None,**params):
        if deadline and time.monotonic()>=deadline:
            raise Failure('remote')
        try:
            result=adapters.call(root+path,token,method,body,**params)
        except Failure as exc:
            if method!='GET' and str(exc)=='remote':
                raise Failure('cloudUncertain') from None
            raise
        if isinstance(result,dict) and result.get('success') is False:
            raise Failure('cloudRejected')
        return result

    if internal:
        return (doprax_inventory if dop else manage_inventory)(call,{server_id(provider,rid) for rid in data['selected']})
    if cmd=='machines':
        return doprax_inventory(call) if dop else manage_inventory(call)
    if cmd=='catalog':
        return catalog(provider,call)
    if cmd=='create':
        name=data['name']
        check(isinstance(name,str) and re.fullmatch('[A-Za-z0-9][A-Za-z0-9-]{1,61}[A-Za-z0-9]',name))
        if dop:
            check(data['image'] in ('default','ubuntu_24_04'))
            body=dict(service_type='vm',name=name,plan=data['plan'],location=slug(data['region']),
                      idempotency_key=secrets.token_hex(16))
            if data['image']!='default':
                body['os']=data['image']
            created=call('/v3/services/','POST',body)
            try:
                return dict(accepted=True,reference=server_id(provider,created['service_id']))
            except (Failure,KeyError,TypeError):
                raise Failure('cloudUncertain') from None
        project=slug(data['project'])
        check(len(name)>=6)
        body=dict(hostname=name,location=int(number(data['region'])),plan=int(number(data['plan'])),os=int(number(data['image'])))
        response=call('/projects/'+project+'/servers','POST',body)
        try:
            created=response['data']
            result=dict(accepted=True,reference=project+'.'+slug(created.get('hash') or created['id']))
        except (Failure,KeyError,TypeError,AttributeError):
            raise Failure('cloudUncertain') from None
        if created.get('password'):
            result['initialPassword']=created['password']
            result['initialUsername']=created.get('username')
        return result
    rid=server_id(provider,data['rid'])
    if dop:
        path='/v2/services/instances/'+rid+'/'
        snapshots=path+'snapshots/'
    else:
        project,server=rid.split('.')
        path='/projects/'+project+'/servers/'+server
        snapshots='/servers/'+server+'/snapshots'
    if cmd=='absent':
        return call(path,check_absent=True)
    if cmd=='copies':
        return [dict(name=r.get('description') or r.get('name') or str(r.get('id','')),
                     kind='snapshot',created=r.get('created_at')) for r in rows(call(snapshots),'snapshots','items','results')]
    if cmd=='snapshot':
        body=None
        if dop:
            check(isinstance(data['name'],str) and 0<len(data['name'].strip())<=128)
            body=dict(description=data['name'],idempotency_key=secrets.token_hex(16))
        call(snapshots,'POST',body)
    elif dop:
        action={'powerOn':'start','shutdown':'stop','reboot':'reboot','delete':'delete'}[cmd]
        call(path+'operations/','POST',dict(action=action,idempotency_key=secrets.token_hex(16)))
    elif cmd=='delete':
        call(path,'DELETE')
    else:
        action={'powerOn':'start','shutdown':'stop','reboot':'restart','resize':'resize','rebuild':'rebuild'}[cmd]
        body=None
        if cmd=='resize':
            body=dict(plan=int(number(data['plan'])))
        if cmd=='rebuild':
            body=dict(os=int(number(data['image'])))
        call('/server-action/'+server+'/'+action,'POST',body)
    return dict(accepted=True,reference=rid)
