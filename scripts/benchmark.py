#!/usr/bin/env python3
"""Read-only /proc sampling. No screen capture or GPU configuration changes."""
import argparse,json,os,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--label',required=True);p.add_argument('--seconds',type=float,default=15);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
ticks=os.sysconf('SC_CLK_TCK')
def sample():
 out={}
 for d in Path('/proc').iterdir():
  if not d.name.isdigit():continue
  try:
   name=(d/'comm').read_text().strip();cmd=(d/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
   if name not in ('kwin_wayland','plasmashell','quickshell','qs') and not ('python' in name and any(s in cmd for s in ('macshell_plasma.py run','macshell-plasma-bridge daemon'))):continue
   st=(d/'stat').read_text().rsplit(')',1)[1].split();mem={}
   try:
    for line in (d/'smaps_rollup').read_text().splitlines():
     if line.startswith(('Rss:','Pss:')):k,v,*_=line.split();mem[k.rstrip(':')]=int(v)
   except OSError:mem={'unavailable':'permission denied'}
   engines={}
   try:fds=list((d/'fdinfo').iterdir())
   except OSError:fds=[]
   for fd in fds:
    txt=fd.read_text();drm={line.split(':',1)[0]:line.split(':',1)[1].strip() for line in txt.splitlines() if line.startswith('drm-')}
    client=drm.get('drm-client-id','')
    for key,value in drm.items():
     if key.startswith('drm-engine-') and value.endswith(' ns'):engines[client+':'+key]=int(value.split()[0])
   out[d.name]={'name':name,'cpu_ticks':int(st[11])+int(st[12]),'memory_kib':mem,'gpu_engine_ns':engines}
  except (OSError,ValueError,IndexError):continue
 return out
before=sample();start=time.monotonic();time.sleep(a.seconds);after=sample();elapsed=time.monotonic()-start;rows=[]
for pid,s in after.items():
 if pid not in before:continue
 prev=before[pid];rows.append({'pid':int(pid),'name':s['name'],'cpu_percent_one_core':round((s['cpu_ticks']-prev['cpu_ticks'])/ticks/elapsed*100,2),'memory_kib':s['memory_kib'],'gpu_engine_percent':{k:round((v-prev['gpu_engine_ns'][k])/elapsed/1e9*100,2) for k,v in s['gpu_engine_ns'].items() if k in prev['gpu_engine_ns']}})
r={'label':a.label,'timestamp':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'duration_seconds':round(elapsed,2),'processes':rows,'limits':'Single live desktop sample; background applications uncontrolled. GPU fdinfo engine accounting, not global GPU utilization. No compositor frame timing available; no gaming benchmark performed.'}
a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
