# -*- coding: utf-8 -*-
import subprocess, time
def get_pids():
    out = subprocess.run(['netstat','-ano'], capture_output=True, text=True).stdout
    pids=set()
    for line in out.splitlines():
        parts=line.split()
        if len(parts)>=5 and parts[1].endswith(':8000') and parts[3]=='LISTENING':
            pids.add(parts[4])
    return pids
for i in range(4):
    pids=get_pids()
    print('ROUND',i,'PIDS',sorted(pids))
    if not pids:
        break
    for pid in pids:
        r=subprocess.run(['taskkill','/F','/PID',pid], capture_output=True, text=True)
        print('KILL',pid,'rc',r.returncode,(r.stdout or '').strip(),(r.stderr or '').strip())
    time.sleep(1)
print('FINAL',sorted(get_pids()))
