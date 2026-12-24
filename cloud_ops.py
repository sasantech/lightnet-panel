"""Fixed provider operations. No arbitrary paths, methods, user data or shell commands."""
import re
import time
import secrets
from cryptography.hazmat.primitives.serialization import load_ssh_public_key
import adapters
import vm_cloud
from adapters import check, Failure

H,D,L="Hetzner","DigitalOcean","Linode"
ROOT={H:"https://api.hetzner.cloud/v1",D:"https://api.digitalocean.com/v2",L:"https://api.linode.com/v4"}
SERVERS={H:"/servers",D:"/droplets",L:"/linode/instances"}
KEYS={H:"/ssh_keys",D:"/account/keys",L:"/profile/sshkeys"}
READ={"catalog","keys","copies","machines"}
WRITES={"rebuild","create","delete","reboot","powerOn","shutdown","resize","snapshot","enableBackup","disableBackup","addKey","deleteKey"}


def identifier(value):
    check(isinstance(value,str) and re.fullmatch(r'[1-9][0-9]{0,19}',value))
    return value


def server_id(provider,value):
    if provider in vm_cloud.SUPPORTED:
        return vm_cloud.server_id(provider,value)
    return identifier(value)


def label(value):
    check(isinstance(value,str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9-]{1,61}[a-zA-Z0-9]',value))
    return value


def public_key(value):
    check(isinstance(value,str) and len(value)<=4096 and '\n' not in value and '\r' not in value)
    check(value.startswith(('ssh-ed25519 ','ssh-rsa ')))
    try:
        load_ssh_public_key(value.encode())
    except Exception:
        raise Failure("badKey") from None
    return value


def request(provider,token,data,deadline=None):
    cmd=data['cmd']
    if provider in vm_cloud.SUPPORTED:
        return vm_cloud.request(provider,token,data,deadline)
    check(provider in ROOT and cmd in READ|WRITES|{'absent'})
    base=SERVERS[provider]
    def get(path,**params):
        if deadline and time.monotonic()>deadline:
            raise Failure('remote')
        return adapters.call(ROOT[provider]+path,token,**params)
    def pages(path,field,**params):
        spec=adapters.providers[provider]
        for n in range(1,101):
            page=get(path,page=n,**{spec.size_key:50},**params)
            yield from page['data' if provider==L else field]
            if not spec.more(page,n):
                return
        raise Failure('remote')
    def send(path,body=None,method="POST"):
        try:
            response=adapters.call(ROOT[provider]+path,token,method,body)
        except Failure as e:
            if str(e)=='remote':
                raise Failure('cloudUncertain') from None
            raise
        # Only the initial password for a password-based create can reach the confirmation response.
        resource=response.get('server') or response.get('droplet') or response.get('action') or response
        result=dict(accepted=True,reference=resource.get('id'))
        if cmd=='rebuild' or (cmd=='create' and not data.get('key')):
            password=response.get('root_password') if provider==H else body.get('root_pass')
            if isinstance(password,str) and password:
                result['initialPassword']=password
        return result
    def key_list():
        return [dict(id=str(k['id']),name=k.get('name') or k.get('label'),
                     public=k.get('public_key') or k.get('ssh_key'))
                for k in pages(KEYS[provider],'ssh_keys')]
    if cmd=='machines':
        return adapters.inventory(provider,token,deadline)
    if cmd=='keys':
        return key_list()
    if cmd=='addKey':
        name=label(data['name'])
        value=public_key(data['public'])
        return send(KEYS[provider],dict(label=name,ssh_key=value) if provider==L else dict(name=name,public_key=value))
    if cmd=='deleteKey':
        rid=identifier(data['rid'])
        check(any(k['id']==rid and k['name']==data['name'] and k['public']==data['public'] for k in key_list()))
        return send(KEYS[provider]+'/'+rid,method='DELETE')
    if cmd=='catalog':
        plans=[]
        images=[]
        regions={}
        countries={}
        if provider==H:
            locations={r['name']:r for r in pages('/locations','locations')}
            currency=get('/pricing')['pricing']['currency']
            for row in pages('/server_types','server_types'):
                if row.get('deprecated'):
                    continue
                for price in row['prices']:
                    region=price['location']
                    location=locations.get(region,{})
                    regions[region]=location.get('city') or region
                    countries[region]=location.get('country','').upper()
                    plans.append(dict(id=row['name'],region=region,arch=row.get('architecture'),
                        **adapters.capacity(H,{'server_type':row}),currency=currency,
                        monthly=price['price_monthly']['gross'],hourly=price['price_hourly']['gross']))
            for image in pages('/images','images',type='system'):
                if image.get('name') and not image.get('deprecated') and image.get('status')=='available':
                    images.append(dict(id=str(image['id']),name=image['name'],arch=image.get('architecture')))
        elif provider==D:
            for row in pages('/sizes','sizes'):
                if row.get('available'):
                    for region in row['regions']:
                        regions[region]=region
                        countries[region]=adapters.regions.get(region[:3],'')
                        plans.append(dict(id=row['slug'],region=region,**adapters.capacity(D,row),
                            currency='USD',monthly=row['price_monthly'],hourly=row['price_hourly']))
            for image in pages('/images','images',type='distribution'):
                if image.get('slug') and image.get('public'):
                    images.append(dict(id=image['slug'],name=image['slug'],regions=image.get('regions')))
        else:
            for r in pages('/regions',''):
                if 'Linodes' in r.get('capabilities',[]):
                    regions[r['id']]=r['label']
                    countries[r['id']]=r.get('country','').upper()
            for row in pages('/linode/types',''):
                if row.get('successor'):
                    continue
                by_region={p['id']:p for p in row.get('region_prices',[])}
                for region in regions:
                    price=by_region.get(region,row['price'])
                    plans.append(dict(id=row['id'],region=region,**adapters.capacity(L,{'specs':row}),
                        currency='USD',monthly=price['monthly'],hourly=price['hourly']))
            for image in pages('/images',''):
                if image.get('is_public') and not image.get('deprecated') and image.get('status')=='available':
                    images.append(dict(id=image['id'],name=image['label']))
        return dict(plans=plans,images=images,regions=regions,countries=countries)
    if cmd in ('create','resize'):
        plan=data['plan']
        check(re.fullmatch('[a-zA-Z0-9._-]{1,100}',plan))
    if cmd=='create':
        name=label(data['name'])
        region,image=data['region'],data['image']
        key=identifier(data['key']) if data.get('key') else None
        access={'ssh_keys':[int(key)]} if key else {}
        check(re.fullmatch('[a-z0-9-]{1,64}',region) and re.fullmatch('[a-zA-Z0-9_./-]{1,128}',image))
        if provider==H:
            return send(base,dict(name=name,server_type=plan,location=region,image=int(identifier(image)),**access))
        if provider==D:
            return send(base,dict(name=name,size=plan,region=region,image=image,**access))
        if not key:
            return send(base,dict(label=name,type=plan,region=region,image=image,root_pass=secrets.token_urlsafe(27)))
        pub=next((k['public'] for k in key_list() if k['id']==key),None)
        return send(base,dict(label=name,type=plan,region=region,image=image,authorized_keys=[public_key(pub)]))
    rid=identifier(data['rid'])
    path=base+'/'+rid
    if cmd=='absent':
        return get(path,check_absent=True)
    if cmd=='rebuild':
        image=data['image']
        check(isinstance(image,str) and re.fullmatch('[a-zA-Z0-9_./-]{1,128}',image))
        if provider==H:
            return send(path+'/actions/rebuild',dict(image=int(identifier(image))))
        if provider==D:
            return send(path+'/actions',dict(type='rebuild',image=image))
        return send(path+'/rebuild',dict(image=image,root_pass=secrets.token_urlsafe(27)))
    if cmd=='copies':
        if provider==H:
            return [dict(name=r.get('description') or str(r['id']),kind=r['type'],created=r['created'])
                    for r in pages('/images','images',type=['backup','snapshot'])
                    if str((r.get('created_from') or {}).get('id'))==rid]
        if provider==D:
            return [dict(name=r['name'],kind=kind,created=r['created_at'])
                    for kind in ('backups','snapshots') for r in pages(path+'/'+kind,kind)]
        rows=get(path+'/backups')
        rows=rows.get('data',rows)
        return [dict(name=r.get('label') or str(r['id']),kind=r['type'],created=r['created'])
                for r in rows['automatic']+[(rows.get('snapshot') or {}).get('current'),(rows.get('snapshot') or {}).get('in_progress')] if r]
    if cmd=='delete':
        return send(path,method='DELETE')
    if cmd=='snapshot':
        name=label(data['name'])
        if provider==H:
            return send(path+'/actions/create_image',dict(type='snapshot',description=name))
        if provider==D:
            return send(path+'/actions',dict(type='snapshot',name=name))
        return send(path+'/backups',dict(label=name))
    if cmd=='resize':
        if provider==H:
            return send(path+'/actions/change_type',dict(server_type=plan,upgrade_disk=False))
        if provider==D:
            return send(path+'/actions',dict(type='resize',size=plan,disk=False))
        return send(path+'/resize',dict(type=plan,allow_auto_disk_resize=False))
    verbs={'powerOn':('poweron','power_on','boot'),'shutdown':('shutdown','shutdown','shutdown'),
           'reboot':('reboot','reboot','reboot'),'enableBackup':('enable_backup','enable_backups','backups/enable'),
           'disableBackup':('disable_backup','disable_backups','backups/cancel')}
    verb=verbs[cmd][(H,D,L).index(provider)]
    if provider==D:
        return send(path+'/actions',dict(type=verb))
    return send(path+('/actions/' if provider==H else '/')+verb,{})
