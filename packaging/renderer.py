#!/usr/bin/env python3
"""Scoped user-local renderer installation and TTY recovery; never loads KWin."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

EXPECTED_VERSION='6.8.3'
SYSTEM_PLUGIN=Path('/usr/lib/qt6/plugins/kwin/effects/plugins/macshell_refraction.so')
KWIN_LIBRARY=Path('/usr/lib/libkwin.so.6.8.3')
SYSTEM_STATE=Path('/var/lib/macshell-plasma-renderer')

def paths():
    config=Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config')))
    data=Path(os.environ.get('XDG_DATA_HOME',str(Path.home()/'.local/share')))
    state=Path(os.environ.get('XDG_STATE_HOME',str(Path.home()/'.local/state')))
    prefs=Path(os.environ.get('MACSHELL_PLASMA_CONFIG_DIR',str(config/'macshell-plasma')))
    return dict(plugin=data/'macshell-plasma-renderer/qt6/plugins/kwin/effects/plugins/macshell_refraction.so',environment=config/'plasma-workspace/env/macshell-renderer.sh',gate=config/'macshell/advanced-renderer-enabled',marker=prefs/'renderer-install.json',preferences=prefs/'glass.json',state=state/'macshell-plasma/renderer')

def digest(path):
    if path.is_symlink(): raise RuntimeError('Refusing symlink: '+str(path))
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None

def atomic(path,content):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.renderer-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(content); f.flush(); os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)

def kwin_version():
    result=subprocess.run(['/usr/bin/kwin_wayland','--version'],capture_output=True,text=True,check=True,timeout=5,env={'PATH':'/usr/bin:/bin','QT_QPA_PLATFORM':'offscreen'})
    match=re.search(r'kwin(?:_wayland)?\s+(\d+\.\d+\.\d+)',result.stdout+result.stderr,re.I)
    if not match: raise RuntimeError('Cannot determine exact KWin version')
    return match.group(1)

def approved():
    p=paths()
    try:
        marker=json.loads(p['marker'].read_text())
        plugin=Path(marker.get('pluginPath',str(p['plugin'])))
        if plugin not in (p['plugin'],SYSTEM_PLUGIN): return False
        return marker.get('approved') is True and marker['kwinVersion']==EXPECTED_VERSION==kwin_version() and marker['sha256']==digest(plugin) and marker.get('kwinLibrarySha256')==digest(KWIN_LIBRARY) and p['gate'].read_text().strip()=='KWin-'+EXPECTED_VERSION
    except (OSError,ValueError,KeyError,RuntimeError,subprocess.SubprocessError): return False

def install(source,approve=False,system=False):
    if not approve: raise RuntimeError('First main-session activation requires explicit user approval; pass --approve only after it is granted')
    if kwin_version()!=EXPECTED_VERSION: raise RuntimeError('Exact KWin ABI mismatch; rebuild and validate before installation')
    if not source.is_file() or source.is_symlink() or source.read_bytes()[:4]!=b'\x7fELF': raise RuntimeError('Expected regular ELF effect plugin')
    if system and digest(SYSTEM_PLUGIN)!=digest(source): raise RuntimeError('System plugin has not been installed with the expected hash')
    p=paths(); backup=p['state']/('backup-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    backup.mkdir(parents=True,mode=0o700)
    manifest={'version':1,'home':str(Path.home()),'entries':{}}
    for key in ('plugin','gate','marker','preferences','environment'):
        target=p[key]; before=digest(target)
        if before is not None:
            shutil.copyfile(target,backup/key)
            if digest(backup/key)!=before: raise RuntimeError('Backup verification failed')
        manifest['entries'][key]={'path':str(target),'before':before,'after':before}
    # Save the recovery manifest before any installation mutation.
    atomic(backup/'manifest.json',json.dumps(manifest,indent=2).encode())
    def write(key,content):
        # Record expected replacement first so interrupted install remains recoverable.
        manifest['entries'][key]['after']=hashlib.sha256(content).hexdigest()
        atomic(backup/'manifest.json',json.dumps(manifest,indent=2).encode())
        atomic(p[key],content)
    write('plugin',source.read_bytes())
    write('marker',json.dumps({'approved':True,'kwinVersion':EXPECTED_VERSION,'sha256':digest(p['plugin']),'backup':str(backup),'pluginPath':str(SYSTEM_PLUGIN if system else p['plugin']),'kwinLibrarySha256':digest(KWIN_LIBRARY)},indent=2).encode())
    write('gate',('KWin-'+EXPECTED_VERSION+'\n').encode())
    import shlex
    plugin_root=p['plugin'].parents[3]
    if not system:
        env_body = (
            '# MacShell renderer only; applied on next Plasma (KDE) login.\n'
            'case ":${XDG_CURRENT_DESKTOP:-}:${XDG_SESSION_DESKTOP:-}:" in\n'
            '    *:KDE:*|*:kde:*|*:plasma:*|*:PLASMA:*)\n'
            '        export QT_PLUGIN_PATH=' + shlex.quote(str(plugin_root)) + '"${QT_PLUGIN_PATH:+:$QT_PLUGIN_PATH}"\n'
            '        ;;\n'
            'esac\n'
        )
        write('environment', env_body.encode())
    # Standalone Python copy works from a TTY even if MacShell has been removed.
    shutil.copyfile(Path(__file__),backup/'renderer-recovery.py')
    python=shutil.which('python3') or '/usr/bin/python3'
    import shlex
    for name,args in [('emergency-disable.sh','disable'),('rollback.sh','rollback '+shlex.quote(str(backup)))]:
        script=backup/name
        atomic(script,('#!/bin/sh\nexec '+shlex.quote(python)+' '+shlex.quote(str(backup/'renderer-recovery.py'))+' '+args+'\n').encode()); script.chmod(0o700)
    print(json.dumps({'backup':str(backup),'plugin':str(p['plugin']),'loaded':False,'pluginPathDiscoverable':bool(system),'residentCodeVerified':False,'freshCompositorRequired':True,'requiresLogin':True}))
    return backup

def disable():
    p=paths()
    try: backup=Path(json.loads(p['marker'].read_text())['backup'])
    except (OSError,ValueError,KeyError): backup=None
    # Disable first: no compositor, DBus, desktop process, or global theme required.
    for key in ('gate','marker','environment'):
        if p[key].is_symlink(): raise RuntimeError('Refusing symlink: '+str(p[key]))
        p[key].unlink(missing_ok=True)
    try: preferences=json.loads(p['preferences'].read_text())
    except (OSError,ValueError): preferences={}
    preferences.update(renderer='native',profile='balanced')
    atomic(p['preferences'],json.dumps(preferences,indent=2).encode())
    if backup:
        manifest=json.loads((backup/'manifest.json').read_text())
        for key in ('gate','marker','environment','preferences'): manifest['entries'][key]['after']=digest(p[key])
        atomic(backup/'manifest.json',json.dumps(manifest,indent=2).encode())
    # An already loaded instance is unloaded by optional explicit command, or logout.
    print('Advanced activation disabled; Native Blur selected. Log out if the effect is currently loaded.')

def rollback(backup):
    manifest=json.loads((backup/'manifest.json').read_text()); p=paths()
    if manifest['home']!=str(Path.home()): raise RuntimeError('Backup belongs to a different home')
    # Compare-and-swap: validate every file before any restoration.
    for key,entry in manifest['entries'].items():
        if key not in ('plugin','gate','marker','preferences','environment') or str(p[key])!=entry['path']: raise RuntimeError('Backup scope mismatch')
        current=digest(p[key])
        if current not in (entry['after'],entry['before']): raise RuntimeError('File changed since install; retain it: '+str(p[key]))
        if entry['before'] is not None and digest(backup/key)!=entry['before']: raise RuntimeError('Backup checksum mismatch')
    for key,entry in manifest['entries'].items():
        if entry['before'] is None: p[key].unlink(missing_ok=True)
        else: atomic(p[key],(backup/key).read_bytes())
    print('Renderer-only rollback complete. No global KDE configuration changed.')

def install_system(source,expected_sha256):
    """Explicit polkit entry point: only a fixed plugin path is writable."""
    import pwd
    if os.geteuid()!=0 or not os.environ.get('PKEXEC_UID','').isdigit():
        raise RuntimeError('Run only through explicit pkexec authorization')
    uid=int(os.environ['PKEXEC_UID'])
    if uid==0: raise RuntimeError('Expected an unprivileged invoking user')
    pwd.getpwuid(uid)
    if not re.fullmatch('[0-9a-f]{64}',expected_sha256): raise RuntimeError('Invalid expected checksum')
    # Pin content in memory before validation and copy; never execute staged code.
    fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        import stat
        info=os.fstat(fd)
        if info.st_uid!=uid or not stat.S_ISREG(info.st_mode) or info.st_size>32*1024*1024:
            raise RuntimeError('Plugin must be a regular file owned by invoking user, <=32 MiB')
        with os.fdopen(fd,'rb',closefd=False) as f: content=f.read()
    finally: os.close(fd)
    if content[:4]!=b'\x7fELF' or hashlib.sha256(content).hexdigest()!=expected_sha256: raise RuntimeError('Staged plugin checksum mismatch')
    if kwin_version()!=EXPECTED_VERSION: raise RuntimeError('KWin exact version mismatch')
    backup=SYSTEM_STATE/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    backup.mkdir(parents=True,mode=0o700)
    previous=digest(SYSTEM_PLUGIN)
    if previous is not None:
        atomic(backup/'previous.so',SYSTEM_PLUGIN.read_bytes())
        if digest(backup/'previous.so')!=previous: raise RuntimeError('Backup verification failed')
    atomic(backup/'manifest.json',json.dumps({'target':str(SYSTEM_PLUGIN),'before':previous,'after':expected_sha256,'kwinVersion':EXPECTED_VERSION,'kwinLibrarySha256':digest(KWIN_LIBRARY),'invokingUid':uid}).encode())
    atomic(SYSTEM_PLUGIN,content); SYSTEM_PLUGIN.chmod(0o644)
    print(json.dumps({'installed':str(SYSTEM_PLUGIN),'backup':str(backup),'loaded':False,'userApprovalMarkerWritten':False}))


def rollback_system(backup):
    if os.geteuid()!=0 or not os.environ.get('PKEXEC_UID','').isdigit(): raise RuntimeError('Explicit pkexec authorization required')
    root=SYSTEM_STATE
    if backup.parent!=root or backup.is_symlink(): raise RuntimeError('Invalid scoped backup directory')
    manifest_path=backup/'manifest.json'
    if manifest_path.is_symlink() or manifest_path.stat().st_uid!=0: raise RuntimeError('Untrusted backup manifest')
    m=json.loads(manifest_path.read_text())
    if m['target']!=str(SYSTEM_PLUGIN) or m['invokingUid']!=int(os.environ['PKEXEC_UID']): raise RuntimeError('Backup scope or owner mismatch')
    if digest(SYSTEM_PLUGIN)!=m['after']: raise RuntimeError('System plugin changed; refusing overwrite')
    if m['before'] is None: SYSTEM_PLUGIN.unlink()
    else:
        if digest(backup/'previous.so')!=m['before']: raise RuntimeError('Backup checksum mismatch')
        atomic(SYSTEM_PLUGIN,(backup/'previous.so').read_bytes()); SYSTEM_PLUGIN.chmod(0o644)
    print('System renderer-only rollback complete. Loaded compositor remains untouched.')


def main():
    parser=argparse.ArgumentParser(description=__doc__); sub=parser.add_subparsers(dest='action',required=True)
    ins=sub.add_parser('install'); ins.add_argument('plugin',type=Path); ins.add_argument('--approve',action='store_true'); ins.add_argument('--system',action='store_true')
    adm=sub.add_parser('install-system'); adm.add_argument('plugin',type=Path); adm.add_argument('--expected-sha256',required=True)
    sr=sub.add_parser('rollback-system'); sr.add_argument('backup',type=Path)
    sub.add_parser('disable'); sub.add_parser('status'); sub.add_parser('uninstall')
    rb=sub.add_parser('rollback'); rb.add_argument('backup',type=Path)
    args=parser.parse_args()
    if args.action=='install': install(args.plugin,args.approve,args.system)
    elif args.action=='install-system': install_system(args.plugin,args.expected_sha256)
    elif args.action=='rollback-system': rollback_system(args.backup)
    elif args.action=='disable': disable()
    elif args.action=='status': print(json.dumps({'approvedAndCompatible':approved(),'paths':{k:str(v) for k,v in paths().items()}}))
    elif args.action=='uninstall':
        p=paths()
        marker=json.loads(p['marker'].read_text())
        if digest(p['plugin'])!=marker['sha256']: raise RuntimeError('Plugin changed since installation; refusing removal')
        disable(); p['plugin'].unlink(missing_ok=True)
    else: rollback(args.backup)

if __name__=='__main__': main()
