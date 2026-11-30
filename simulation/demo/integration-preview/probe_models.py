"""Optional CPU smoke probe for the supplied ONNX files. It cannot command either system."""
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np
import onnxruntime as ort
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from simulation.sim.scenarios import SCENARIO_CATALOGUE, build_simulation_stack


def main(models):
    cfg, env, phys, _, _, daemon = build_simulation_stack(SCENARIO_CATALOGUE['SCN-A03'])
    dirty = daemon.camera.capture(env, phys)
    env.reset(uniform_dust=0, dust_noise=0)
    clean = daemon.camera.capture(env, phys)
    results = {'onnxruntime': ort.__version__, 'cases': {}, 'models': {},
               'limitations': 'Two synthetic images, CPU smoke only. Forced detector is diagnostic; no commands.'}
    sessions = {}
    for key, name in [('classifier','mobilenet_binary_int8.onnx'),('detector','best_nano_int8.onnx')]:
        f = models / name
        ops = ort.SessionOptions()
        ops.intra_op_num_threads = 2
        sess = ort.InferenceSession(str(f), sess_options=ops, providers=['CPUExecutionProvider'])
        sessions[key] = sess
        results['models'][key] = {
            'file': name, 'sha256': hashlib.sha256(f.read_bytes()).hexdigest(),
            'input': [(x.name,x.shape,x.type) for x in sess.get_inputs()],
            'output': [(x.name,x.shape,x.type) for x in sess.get_outputs()],
            'names_metadata': sess.get_modelmeta().custom_metadata_map.get('names'),
        }
    for key,rgb in [('dust_and_deposit',dirty),('clean',clean)]:
        img = Image.fromarray(rgb)
        x = np.asarray(img.resize((224,224),Image.Resampling.BILINEAR),dtype=np.float32)/255
        x = ((x-np.array([.485,.456,.406],dtype=np.float32))/np.array([.229,.224,.225],dtype=np.float32))
        cls = sessions['classifier']
        start = time.perf_counter()
        logits = cls.run(None,{cls.get_inputs()[0].name: np.ascontiguousarray(x.transpose(2,0,1)[None])})[0].ravel()
        elapsed = time.perf_counter()-start
        p = np.exp(logits-max(logits))
        p = p/p.sum()
        y = np.asarray(img.resize((640,640),Image.Resampling.BILINEAR),dtype=np.float32)/255
        det = sessions['detector']
        scores = det.run(None,{det.get_inputs()[0].name:np.ascontiguousarray(y.transpose(2,0,1)[None])})[0]
        assert np.isfinite(logits).all() and np.isfinite(scores).all()
        # Channels 4 onwards are YOLOv8 class scores, before NMS.
        candidates = scores[0,4:,:]
        results['cases'][key] = {'contamination_probability_index_1':float(p[1]), 'opens_gate':bool(p[1]>=.2),
                                 'classifier_ms_cpu_single_call':1000*elapsed,
                                 'forced_detector_output_shape':list(scores.shape),
                                 'forced_detector_max_score_by_class':candidates.max(axis=1).tolist(),
                                 'candidates_above_0_20_before_nms':int((candidates.max(axis=0)>=.2).sum())}
    print(json.dumps(results,indent=2))


if __name__=='__main__':
    main(Path(sys.argv[1]))
