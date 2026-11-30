"""Actual TCP/background verification; isolated copy, server/client in one process."""
import contextlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import urllib.request

ROOT=Path(__file__).resolve().parents[5]
OUT=Path(__file__).resolve().parent
os.environ['PYTHONDONTWRITEBYTECODE']='1'
with tempfile.TemporaryDirectory(prefix='solarsweeper-p0a-http-review-') as tmp:
    checkout=Path(tmp)
    shutil.copytree(ROOT/'simulation',checkout/'simulation',ignore=shutil.ignore_patterns('reports','__pycache__'))
    shutil.copytree(ROOT/'design-baseline/hardware-v1',checkout/'design-baseline/hardware-v1')
    sys.path.insert(0,str(checkout))
    from simulation.cloud.broker_backend import create_server
    server,orch=create_server(port=0,initial_scenario='SCN-A01')
    thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
    url=f'http://127.0.0.1:{server.server_port}'
    samples=[]
    def get(path):
        with urllib.request.urlopen(url+path,timeout=5) as response:
            body=response.read()
            return json.loads(body) if path.startswith('/api/') else {'status':response.status,'bytes':len(body)}
    def post(path,payload=None):
        request=urllib.request.Request(url+path,data=json.dumps(payload or {}).encode(),headers={'Content-Type':'application/json'},method='POST')
        with urllib.request.urlopen(request,timeout=5) as response: return json.load(response)
    try:
        with (OUT/'http_probe_access.log').open('w') as log, contextlib.redirect_stderr(log):
            assets={path:get(path) for path in ('/','/static/app.js','/static/styles.css')}
            assert all(v['status']==200 for v in assets.values())
            post('/api/control/start')
            deadline=time.monotonic()+15
            while time.monotonic()<deadline:
                s=get('/api/state'); samples.append(s)
                if s['fsm_state']=='COMPLETED': break
                time.sleep(.05)
            assert s['fsm_state']=='COMPLETED'
            completed_at=s['sim_time_s']
            time.sleep(.35); later=get('/api/state'); samples.append(later)
            assert later['sim_time_s']>completed_at
            assert later['stop_status']['outputs_confirmed'] and later['settling']['physical_settled']
            assert later['hardware']['rail12act_mV']<1000
            normal={'completed_at':completed_at,'later_at':later['sim_time_s'],'stop_status':later['stop_status']}
            post('/api/control/load_scenario',{'scenario_id':'SCN-A02'})
            post('/api/control/start'); time.sleep(.2)
            response=post('/api/control/estop'); assert response['accepted']
            deadline=time.monotonic()+4
            while time.monotonic()<deadline:
                s=get('/api/state'); samples.append(s)
                if s['stop_status']['outputs_confirmed'] and s['settling']['physical_settled']: break
                time.sleep(.03)
            assert s['stop_status']['outputs_confirmed'] and not s['hardware']['k1_energized']
            result={'passed':True,'scope':'Actual loopback TCP in disposable copy; wall-scheduled background loop',
                    'assets':assets,'normal_completion':normal,'stop_response':response,'eventual_stop':s['stop_status']}
            (OUT/'http_samples.json').write_text(json.dumps(samples,indent=2))
            (OUT/'http_result.json').write_text(json.dumps(result,indent=2))
            print(json.dumps(result,indent=2))
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)
        orch.stop_background_loop(); orch.repo.conn.close()
