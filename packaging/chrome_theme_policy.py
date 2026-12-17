#!/usr/bin/env python3
"""Remove only BrowserThemeColor from the existing ii-theme Chrome policy.

Privileged apply is explicit. Other policies, browser files and update settings
are never changed. Restore checks the complete post-apply file before writing.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

TARGET = Path('/etc/opt/chrome/policies/managed/ii-theme.json')
BACKUP = Path('/var/lib/macshell-plasma/chrome-theme-policy-backup.json')


def sha(data): return hashlib.sha256(data).hexdigest()


def atomic(path, data, mode=0o600, owner=None):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.macshell-',dir=path.parent)
    try:
        os.fchmod(fd,mode)
        if owner is not None: os.fchown(fd,*owner)
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def apply(target=TARGET, backup=BACKUP):
    if target.is_symlink(): raise RuntimeError('Refusing symlink policy')
    raw=target.read_bytes();data=json.loads(raw)
    if not isinstance(data,dict):raise RuntimeError('Policy must be a JSON object')
    if 'BrowserThemeColor' not in data: return {'changed':False}
    if backup.exists(): raise RuntimeError('Existing backup must be resolved before applying again')
    info=target.stat();removed=data.pop('BrowserThemeColor')
    after=(json.dumps(data,indent=2)+'\n').encode()
    record={'version':1,'target':str(target),'beforeHex':raw.hex(),'afterSha256':sha(after),'mode':info.st_mode&0o777,'uid':info.st_uid,'gid':info.st_gid,'removed':removed}
    atomic(backup,(json.dumps(record,indent=2)+'\n').encode())
    # Fail closed if another policy manager changed this file during preparation.
    if target.read_bytes()!=raw:raise RuntimeError('Policy changed during preparation; no write performed')
    atomic(target,after,record['mode'],(info.st_uid,info.st_gid))
    return {'changed':True,'removedKey':'BrowserThemeColor','backup':str(backup),'preservedKeys':list(data)}


def restore(target=TARGET, backup=BACKUP):
    record=json.loads(backup.read_text())
    if record['target']!=str(target) or target.is_symlink():raise RuntimeError('Backup scope mismatch')
    if sha(target.read_bytes())!=record['afterSha256']:raise RuntimeError('Policy changed after apply; refusing to overwrite')
    atomic(target,bytes.fromhex(record['beforeHex']),record['mode'],(record['uid'],record['gid']))
    backup.unlink()
    return {'restored':True,'path':str(target)}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['status','apply','restore']);args=p.parse_args()
    if args.action=='status':
        data=json.loads(TARGET.read_text());print(json.dumps({'path':str(TARGET),'hasBrowserThemeColor':'BrowserThemeColor' in data,'otherKeys':[k for k in data if k!='BrowserThemeColor']}));return
    if os.geteuid()!=0:p.exit(1,'This explicit appearance-policy change requires administrator approval.\n')
    try:print(json.dumps(globals()[args.action](),indent=2))
    except (OSError,ValueError,RuntimeError) as e:p.exit(1,str(e)+'\n')

if __name__=='__main__':main()
