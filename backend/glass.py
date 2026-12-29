#!/usr/bin/env python3
"""Persistent, direct D-Bus glass controller. stdin/stdout are NDJSON."""
from __future__ import annotations
import json
import math
import os
from pathlib import Path
import sys
import tempfile

DEFAULTS = dict(
    renderer='native',
    profile='balanced',
    variant='clear',
    options=dict(
        blur=8, refraction=1, thickness=18, transparency=.78, tint=.15,
        highlight=.5, shadow=.5, saturation=1.1, radius=1,
        dispersion=.85, rimWidth=22, edgeSoftness=2.0, bevelWidth=10.0,
        blendRadius=24.0, fillRateSaver=1,
    ),
)
LIMITS = dict(
    blur=(0,16), refraction=(0,2.5), thickness=(0,48), transparency=(0,1),
    tint=(0,1), highlight=(0,1.5), shadow=(0,1), saturation=(0,2), radius=(0,2),
    dispersion=(0,3.0), rimWidth=(4,48), edgeSoftness=(0.5,12.0),
    bevelWidth=(1.0,24.0), blendRadius=(0,64.0), fillRateSaver=(0,1),
)
REFRACTION_RENDERERS = ('advanced', 'true-liquid-glass')
LARGE_SURFACE_AREA_PX = 110000

def config_path():
    return Path(os.environ.get('MACSHELL_PLASMA_CONFIG_DIR', str(Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home()/'.config'))) / 'macshell-plasma'))) / 'glass.json'

def normalize(data, previous=None):
    result = json.loads(json.dumps(previous or DEFAULTS))
    req_renderer = data.get('renderer')
    if req_renderer == 'balanced':
        req_renderer = 'native'
    if req_renderer in ('native','translucent','advanced','true-liquid-glass'):
        result['renderer'] = req_renderer
    if data.get('profile') in ('gaming','balanced','ultra'): result['profile'] = data['profile']
    if data.get('variant') in ('clear','tinted'): result['variant'] = data['variant']
    elif 'variant' not in result: result['variant'] = 'clear'
    for key, value in data.get('options', {}).items():
        if key in LIMITS and isinstance(value, (int,float)) and not isinstance(value,bool) and math.isfinite(value):
            lo,hi=LIMITS[key]; result['options'][key]=max(lo,min(hi,value))
    return result

def save(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.glass-')
    try:
        with os.fdopen(fd,'w') as stream:
            json.dump(value,stream); stream.flush(); os.fsync(stream.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)

class Controller:
    def __init__(self):
        self.path=config_path()
        try: self.preferences=normalize(json.loads(self.path.read_text()))
        except (OSError,ValueError,TypeError,AttributeError): self.preferences=normalize({})
        self.suspended=False; self.surfaces={}; self.sent={}; self.attempted=set(); self.owner=None; self.endpoint=None; self.last=None; self.reason='Advanced renderer is not installed or approved'; self.available=False
        self.active_regions=[]; self.disk_mtime=self.path.stat().st_mtime_ns if self.path.exists() else None
        self.eligible=False; self.compatibility_stamp=None; self.approval_stamp=None; self.load_attempted=False; self.pending=False; self.retry_requested=False; self.pid=os.getppid()
    def emit(self):
        requested=self.preferences['renderer']
        profile=self.preferences['profile']
        effective='translucent' if profile=='gaming' or self.suspended else requested
        if effective in REFRACTION_RENDERERS and (not self.available or not self.active_regions): effective='native'
        reason=self.reason
        if requested in REFRACTION_RENDERERS and self.available and not self.active_regions and reason=='ready':
            reason='Waiting for an eligible material region; Native Blur remains active'
        running=effective in REFRACTION_RENDERERS
        state={**self.preferences,'effectiveRenderer':effective,'available':self.available,'advancedAvailable':self.available or self.eligible,
               'rendererLoaded':self.available,'rendererRunning':running,'reason':reason,
               'rendererError':reason if requested in REFRACTION_RENDERERS and effective=='native' and not self.suspended and profile!='gaming' else '',
               'activeRegions':self.active_regions if running else []}
        encoded=json.dumps(state,sort_keys=True)
        if encoded!=self.last: print(encoded,flush=True); self.last=encoded
        return effective
    def message(self,data):
        op=data.get('op')
        if op in ('preferences','reset'):
            if op=='preferences' and data.get('renderer') in REFRACTION_RENDERERS and not self.available:
                # Only an explicit selection can request a failed-effect reload.
                self.retry_requested=self.endpoint is not None
                self.load_attempted=False
            self.preferences=normalize({} if op=='reset' else data, None if op=='reset' else self.preferences)
            save(self.path,self.preferences)
            self.disk_mtime=self.path.stat().st_mtime_ns
        elif op=='suspend':
            self.suspended=data.get('suspended') is True
        elif op=='surfaces':
            self.surfaces={s['id']:s for s in data.get('surfaces',[])[:128] if isinstance(s,dict) and isinstance(s.get('id'),str) and 0<len(s['id'])<=128 and s.get('visible',True)}
        self.schedule()
    def schedule(self):
        if not self.pending:
            self.pending=True; self.GLib.timeout_add(16,self.sync)
    def refresh_eligibility(self):
        # Health-tick file identities cache the expensive version/hash verification.
        # Geometry updates never spawn a process or hash a shared library.
        try:
            sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'packaging')) if 'renderer' not in sys.modules else None
            import renderer
            p=renderer.paths()
            watched=[p['marker'],p['gate'],p['plugin'],renderer.SYSTEM_PLUGIN,renderer.KWIN_LIBRARY,Path('/usr/bin/kwin_wayland')]
            def identity(path):
                try:
                    stat=path.stat()
                    return (str(path),stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns)
                except OSError: return (str(path),None)
            stamp=tuple(identity(path) for path in watched)
            if stamp!=self.compatibility_stamp:
                self.compatibility_stamp=stamp
                self.eligible=renderer.approved()
                self.load_attempted=False
        except Exception:
            self.eligible=False

    def service_owner_changed(self,name,old,new):
        if str(name)!='org.macshell.Refraction': return
        # KWin retains its unique bus identity while the effect's well-known name
        # disappears and returns. The registration cache belongs to the effect.
        self.owner=None; self.endpoint=None; self.available=False
        self.sent={}; self.attempted=set(); self.active_regions=[]
        self.reason='Advanced renderer was unloaded; Native Blur remains available'
        if str(old) and not str(new): self.load_attempted=True
        self.emit()
        if str(new):
            def reconnect_once():
                self.connect(); self.sync(); return False
            self.GLib.idle_add(reconnect_once)

    def connect(self):
        # Both the plugin factory and this loader enforce approval. No autoload config.
        try:
            obj=self.bus.get_object('org.macshell.Refraction','/org/macshell/Refraction',introspect=False)
            endpoint=self.dbus.Interface(obj,'org.macshell.Refraction1')
            owner=str(self.bus.get_name_owner('org.macshell.Refraction'))
            if owner!=self.owner: self.sent={}; self.attempted=set(); self.owner=owner
            status=endpoint.Status(timeout=1)
            if int(status.get('registered',0))==0: self.sent={}; self.attempted=set()
            if int(status.get('protocol',0))!=1: raise RuntimeError('Unsupported renderer protocol')
            self.active_regions=[str(x) for x in status.get('activeRegions',[])]
            self.load_attempted=False
            self.endpoint=endpoint; self.available=bool(status.get('available',False)); self.reason=str(status.get('reason','Unavailable'))
            if not self.available: self.sent={}
            return
        except Exception as error:
            if self.endpoint is not None: self.load_attempted=True
            self.endpoint=None; self.owner=None; self.active_regions=[]; self.available=False; self.sent={}; self.attempted=set(); self.reason='Advanced renderer is not loaded; Native Blur remains available'
        try: approval_stamp=(self.path.parent/'renderer-install.json').stat().st_mtime_ns
        except OSError: approval_stamp=None
        if approval_stamp!=self.approval_stamp: self.load_attempted=False; self.approval_stamp=approval_stamp
        if not self.suspended and not self.load_attempted and self.preferences['renderer'] in REFRACTION_RENDERERS and self.preferences['profile']=='ultra':
            self.load_attempted=True
            try:
                if not self.eligible: self.reason='Advanced renderer is not installed, approved, or compatible'; return
                effect=self.dbus.Interface(self.bus.get_object('org.kde.KWin','/Effects'),'org.kde.kwin.Effects')
                effect.loadEffect('macshell_refraction',timeout=2)
            except Exception as error: self.reason=str(error).split('\n')[0]
    def retry_failed_effect(self):
        if not self.retry_requested: return
        self.retry_requested=False  # Consume before D-Bus; failures never make a loop.
        if self.suspended or self.preferences['profile']=='gaming' or self.preferences['renderer'] not in REFRACTION_RENDERERS: return
        self.refresh_eligibility()
        if not self.eligible or self.endpoint is None or self.available: return
        self.load_attempted=True
        try:
            effect=self.dbus.Interface(self.bus.get_object('org.kde.KWin','/Effects'),'org.kde.kwin.Effects')
            self.endpoint.ClearSurfaces(timeout=1)
            self.sent={}; self.attempted=set(); self.active_regions=[]
            effect.unloadEffect('macshell_refraction',timeout=2)
            self.endpoint=None; self.owner=None
            if not effect.loadEffect('macshell_refraction',timeout=2):
                raise RuntimeError('Advanced renderer could not be reloaded; Native Blur remains available')
            self.connect()
        except Exception as error:
            self.available=False; self.reason=str(error).split('\n')[0]

    def sync(self):
        self.pending=False
        self.retry_failed_effect()
        self.emit()
        if not self.endpoint: return False
        try:
            # Registration follows the requested mode. Reporting Advanced follows
            # actual acknowledgement, so an empty initial Status cannot deadlock
            # registration or mislabel native fallback as active refraction.
            wants_refraction=(self.preferences['renderer'] in REFRACTION_RENDERERS and self.preferences['profile']!='gaming'
                              and not self.suspended and self.available)
            desired=self.surfaces if wants_refraction else {}
            for key in self.attempted-desired.keys(): self.endpoint.UnregisterSurface(key,timeout=1)
            self.attempted.intersection_update(desired)
            next_sent={}
            is_tlg=self.preferences['renderer']=='true-liquid-glass'
            is_tinted=self.preferences.get('variant','clear')=='tinted'
            fill_saver=float(self.preferences['options'].get('fillRateSaver',1))>=0.5
            for key,surface in desired.items():
                fields={k:v for k,v in surface.items() if k not in ('id','pid','visible') and isinstance(v,(int,float,bool)) and math.isfinite(v)}
                if not is_tlg:
                    for mk in [k for k in fields if k=='subCount' or (k.startswith('sub') and len(k)>=5 and k[3] in '0123')]:
                        fields.pop(mk,None)
                radius=fields.get('radius',26); blend=fields.get('blendRadius') if is_tlg else None
                if isinstance(surface.get('windowTitle'),str): fields['windowTitle']=surface['windowTitle'][:256]
                fields.update(self.preferences['options']); fields['radius']=radius
                # Per-region morph blend (P0.3 subRects) wins over the global option in True Liquid Glass.
                if blend is not None: fields['blendRadius']=blend
                base_tint=float(fields.get('tint',0.15))
                base_trans=float(fields.get('transparency',0.78))
                base_hi=float(fields.get('highlight',0.5))
                if is_tinted:
                    fields['tint']=min(0.92, base_tint + 0.18)
                    fields['transparency']=max(0.32, base_trans - 0.16)
                    fields['highlight']=max(0.05, base_hi * 0.82)
                else:
                    fields['tint']=max(0.03, base_tint * 0.72)
                    fields['transparency']=min(0.95, base_trans + 0.08)
                    fields['highlight']=min(1.5, base_hi * 1.18)
                fields['materialStyle']=1 if is_tlg else 0
                area=float(fields.get('width',0))*float(fields.get('height',0))
                fields['largeSurface']=bool(fields.get('largeSurface',False) or (fill_saver and area>LARGE_SURFACE_AREA_PX))
                fields['pid']=self.dbus.UInt32(self.pid)
                if self.sent.get(key)!=fields:
                    self.attempted.add(key)
                    if not self.endpoint.RegisterSurface(key,self.dbus.Dictionary(fields,signature='sv'),timeout=1):
                        continue  # Pending geometry is retried on the health tick.
                next_sent[key]=fields
            self.sent=next_sent
            status=self.endpoint.Status(timeout=1)
            if int(status.get('registered',len(self.attempted)))==0 and self.attempted:
                self.sent={}; self.attempted=set(); self.schedule()
            self.active_regions=[str(x) for x in status.get('activeRegions',[])]
            self.available=bool(status.get('available',False)); self.reason=str(status.get('reason','Unavailable')); self.emit()
        except Exception as error:
            try: self.endpoint.ClearSurfaces(timeout=1)
            except Exception: pass
            self.available=False; self.reason=str(error); self.sent={}; self.attempted=set(); self.active_regions=[]; self.emit()
        return False
    def poll(self):
        try:
            stamp=self.path.stat().st_mtime_ns
            if stamp!=self.disk_mtime:
                self.preferences=normalize(json.loads(self.path.read_text())); self.disk_mtime=stamp
        except (OSError,ValueError,TypeError,AttributeError): pass
        self.refresh_eligibility(); self.connect(); self.sync(); return True
    def run(self):
        try:
            import dbus
            from dbus.mainloop.glib import DBusGMainLoop
            from gi.repository import GLib
            DBusGMainLoop(set_as_default=True)
            self.dbus=dbus; self.GLib=GLib; self.bus=dbus.SessionBus(); self.loop=GLib.MainLoop()
            def availability_changed(available):
                self.available=bool(available)
                if not self.available: self.active_regions=[]; self.reason='GPU context or resource failure'
                self.schedule()
            self.bus.add_signal_receiver(self.service_owner_changed,signal_name='NameOwnerChanged',dbus_interface='org.freedesktop.DBus',bus_name='org.freedesktop.DBus',arg0='org.macshell.Refraction')
            self.bus.add_signal_receiver(availability_changed,signal_name='AvailabilityChanged',dbus_interface='org.macshell.Refraction1',bus_name='org.macshell.Refraction',path='/org/macshell/Refraction')
        except Exception as error:
            self.reason='Session D-Bus unavailable; Native Blur remains available'; self.emit()
            for line in sys.stdin:
                try:
                    data=json.loads(line)
                    if data.get('op') in ('preferences','reset'):
                        self.preferences=normalize({} if data['op']=='reset' else data,None if data['op']=='reset' else self.preferences); save(self.path,self.preferences); self.emit()
                    elif data.get('op')=='suspend':
                        self.suspended=data.get('suspended') is True; self.emit()
                except (ValueError,TypeError,AttributeError): pass
            return
        os.set_blocking(sys.stdin.fileno(),False); buffer=bytearray()
        def read_input(fd,condition):
            try: chunk=os.read(fd,65536)
            except BlockingIOError: return True
            if not chunk: self.loop.quit(); return False
            buffer.extend(chunk)
            if len(buffer)>1048576: buffer.clear()
            while b'\n' in buffer:
                line,_,tail=buffer.partition(b'\n'); buffer[:]=tail
                try: self.message(json.loads(line))
                except (ValueError,TypeError,AttributeError): pass
            return True
        GLib.io_add_watch(sys.stdin.fileno(),GLib.IO_IN|GLib.IO_HUP,read_input)
        GLib.timeout_add_seconds(2,self.poll); self.poll()
        try: self.loop.run()
        finally:
            if self.endpoint:
                try: self.endpoint.ClearSurfaces(timeout=1)
                except Exception: pass

if __name__=='__main__':
    Controller().run()
