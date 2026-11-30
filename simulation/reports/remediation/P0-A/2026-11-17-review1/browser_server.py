"""Review-only server in an isolated copy; no source-tree assets are generated."""
import contextlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[5]
OUT = Path(__file__).resolve().parent
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
with tempfile.TemporaryDirectory(prefix='solarsweeper-p0a-browser-review-') as tmp:
    checkout = Path(tmp)
    shutil.copytree(ROOT/'simulation', checkout/'simulation', ignore=shutil.ignore_patterns('reports', '__pycache__'))
    shutil.copytree(ROOT/'design-baseline/hardware-v1', checkout/'design-baseline/hardware-v1')
    sys.path.insert(0, str(checkout))
    from simulation.cloud.broker_backend import create_server
    server, orch = create_server(port=0, initial_scenario='SCN-A01')
    url = f'http://127.0.0.1:{server.server_port}'
    (OUT/'browser_server.json').write_text(json.dumps({'url':url,'pid':os.getpid(),'isolated_copy':str(checkout)},indent=2))
    print(url, flush=True)
    try:
        with (OUT/'browser_http.log').open('w',encoding='utf-8') as log, contextlib.redirect_stderr(log):
            server.serve_forever()
    finally:
        server.server_close()
        orch.stop_background_loop()
        orch.repo.conn.close()
