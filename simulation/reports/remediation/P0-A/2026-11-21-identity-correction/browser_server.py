"""Serve a disposable simulator with optional replay of the last confirmed snapshot."""
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from urllib.parse import urlsplit

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[4]
with tempfile.TemporaryDirectory(prefix='solarsweeper-p0a-identity-browser-') as tmp:
    isolated = Path(tmp)
    shutil.copytree(ROOT/'simulation', isolated/'simulation', ignore=shutil.ignore_patterns('reports', '__pycache__'))
    shutil.copytree(ROOT/'design-baseline/hardware-v1', isolated/'design-baseline/hardware-v1')
    sys.path.insert(0, str(isolated))
    from simulation.cloud.broker_backend import DigitalTwinOrchestrator, make_http_handler

    orch = DigitalTwinOrchestrator(initial_scenario='SCN-A01')
    Base = make_http_handler(orch)

    class ReviewHandler(Base):
        saved_state = None
        replay_logged = False

        def do_GET(self):
            if urlsplit(self.path).path != '/api/state':
                return super().do_GET()
            mode = (OUT/'browser_mode.txt').read_text(encoding='utf-8').strip()
            if mode == 'replay' and ReviewHandler.saved_state is not None:
                if not ReviewHandler.replay_logged:
                    ReviewHandler.replay_logged = True
                    print('Replaying', ReviewHandler.saved_state['safety_snapshot'], flush=True)
                return self._send_json(ReviewHandler.saved_state)
            state = orch.get_state_payload()
            ev = state['stop_status']['observation_identity']
            identity = state['safety_snapshot']
            if (mode == 'capture' and state['stop_status']['outputs_confirmed'] and state['settling']['physical_settled']
                    and ev and all(ev[key] == identity[key] for key in ('boot_id', 'session_id'))):
                ReviewHandler.saved_state = state
            return self._send_json(state)

    (OUT/'browser_mode.txt').write_text('capture', encoding='utf-8')
    with ThreadingHTTPServer(('127.0.0.1', 0), ReviewHandler) as server:
        orch.start_background_loop()
        url = f'http://127.0.0.1:{server.server_port}'
        (OUT/'browser_server.json').write_text(json.dumps({'url':url, 'pid':os.getpid(), 'isolated_copy':str(isolated)},indent=2),encoding='utf-8')
        print(url, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            orch.stop_background_loop()
            orch.repo.conn.close()
