"""Portable backups. Never extract paths or evaluate dotenv content."""
import base64
import hashlib
import io
import json
import os
import zipfile

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import inventory

PREFIX = b'LIGHTNET_SECRETS_V1='
NAMES = ['panel.enc', '.env']


def cipher(password, salt):
    return AESGCM(hashlib.scrypt(password.encode(), salt=salt, n=65536, r=8,
                                  p=1, dklen=32, maxmem=128 << 20))


def archive(panel, env):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as z:
        for name, body in zip(NAMES, (panel, env)):
            z.writestr(zipfile.ZipInfo(name), body)
    return stream.getvalue()


def encode(state, private, password):
    salt = os.urandom(16)
    aes = cipher(password, salt)
    def seal(obj, context):
        nonce = os.urandom(12)
        return nonce + aes.encrypt(nonce, json.dumps(obj,ensure_ascii=False).encode(), context)
    panel = salt + seal(state, b'Lightnet panel v2')
    env = PREFIX + base64.b64encode(seal(private, hashlib.sha256(panel).digest())) + b'\n'
    return base64.b64encode(archive(panel, env)).decode()


def decode(raw, password):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.namelist()!=NAMES or any(i.compress_type or i.file_size>len(raw) for i in z.infolist()):
            raise ValueError()
        panel, env = map(z.read, NAMES)
    if archive(panel, env)!=raw or not env.startswith(PREFIX) or not env.endswith(b'\n'):
        raise ValueError()
    secret = base64.b64decode(env[len(PREFIX):-1], validate=True)
    aes = cipher(password, panel[:16])
    state = json.loads(aes.decrypt(panel[16:28], panel[28:], b'Lightnet panel v2'))
    private = json.loads(aes.decrypt(secret[:12], secret[12:], hashlib.sha256(panel).digest()))
    if not isinstance(private,dict):
        raise ValueError()
    return state, private


def credentials(directory, db, state, tokens):
    rows = dict(db.execute("select k,v from config where k in ('ssh_identities','telegram')"))
    profiles = json.loads(rows.get('ssh_identities','{}'))
    telegram = json.loads(rows.get('telegram','{}'))
    def reveal(value):
        return inventory.vault(directory).decrypt(value.encode()).decode()
    for profile in profiles.values():
        profile['secret'] = reveal(profile['secret'])
    if telegram:
        telegram['secret'] = reveal(telegram['secret'])
    accounts = {k:inventory.decrypt(directory,tokens[k]) for k in state['accounts'] if k in tokens}
    ssh = {sid:reveal(tokens['ssh:'+sid]) for sid in state['servers'] if 'ssh:'+sid in tokens}
    return dict(accounts=accounts,ssh=ssh,profiles=profiles,telegram=telegram)


def rekey(directory, state, private):
    """Prepare all protected values before changing the destination database."""
    def protect(value):
        return inventory.vault(directory).encrypt(value.encode()).decode()
    tokens = {}
    for key,value in private['accounts'].items():
        if key not in state['accounts']:
            raise ValueError()
        tokens[key] = inventory.encrypt(directory,value)
    for sid,value in private['ssh'].items():
        server = state['servers'][sid]
        login = json.loads(value)
        if login['identity'] != [server.get(k) for k in ('address','sshPort','sshUser')]:
            raise ValueError()
        login.pop('pin',None)
        tokens['ssh:'+sid] = protect(json.dumps(login))
    profiles = private['profiles']
    for profile in profiles.values():
        profile['secret'] = protect(profile['secret'])
    config = {'ssh_identities':json.dumps(profiles)}
    telegram = private['telegram']
    if telegram:
        telegram.update(secret=protect(telegram['secret']),enabled=False)
        config['telegram'] = json.dumps(telegram)
    return tokens, config
