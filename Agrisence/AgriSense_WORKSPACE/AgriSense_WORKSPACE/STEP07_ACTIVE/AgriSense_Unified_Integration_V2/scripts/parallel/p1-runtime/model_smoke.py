"""Run one immutable real-model node and record its unmodified return values."""
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
NODES = (
    'test_tomato_climate_real_pipeline_loads_and_predicts',
    'test_cucumber_climate_real_inference',
    'test_tomato_disease_real_inference_real_weights',
    'test_cucumber_disease_real_inference_real_weights',
    'test_tomato_gru_real_inference_does_not_silently_fall_back',
    'test_cucumber_pipeline_missing_artifact_fails_closed',
    'test_missing_gru_artifact_fails_closed',
    'test_tomato_pipeline_rejects_wrong_reading_count',
    'test_disease_endpoint_rejects_unsupported_crop_422',
    'test_disease_endpoint_real_end_to_end_both_crops',
)


def main():
    node = NODES[int(sys.argv[1])-1] if sys.argv[1] in tuple(map(str, range(1,11))) else None
    if not node:
        return 2
    scratch = Path(os.environ['HOME'])
    if scratch.resolve() != scratch or scratch.stat().st_uid != os.getuid() or scratch.stat().st_mode & 0o077 or Path(os.environ['AGRISENSE_DB_PATH']).parent != scratch:
        return 2
    def audit(event, args):
        if event in ('socket.connect', 'socket.getaddrinfo', 'socket.bind', 'socket.sendto', 'subprocess.Popen', 'os.system'):
            raise PermissionError(f'smoke isolation denies {event}')
    sys.addaudithook(audit)
    sys.path.insert(0,str(ROOT))
    import pytest
    outputs = []
    paths = {str(ROOT / f) for f in ('models/prediction_pipeline.py','models/cucumber_prediction_pipeline.py','agrisense/adapters.py')}
    def profile(frame, event, result):
        if event == 'return' and frame.f_code.co_filename in paths and frame.f_code.co_name == 'predict' and isinstance(result, dict):
            output=json.dumps(result,sort_keys=True,default=str)
            outputs.append(dict(source=str(Path(frame.f_code.co_filename).relative_to(ROOT)), values=json.loads(output), sha256=hashlib.sha256(output.encode()).hexdigest()))
    start=time.monotonic()
    sys.setprofile(profile)
    try:
        rc=int(pytest.main(['-q','-p','no:cacheprovider',f'--basetemp={scratch}/pytest',f'tests/test_m3_b_real_models.py::{node}']))
    finally:
        sys.setprofile(None)
    if int(sys.argv[1])<=4 and not outputs and rc==0:
        rc=22
    print('SMOKE_RESULT='+json.dumps(dict(node=node, outputs=outputs, executable=sys.executable, resolved=os.readlink('/proc/self/exe'), exit=rc, seconds=time.monotonic()-start, max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))
    return rc


if __name__=='__main__':
    raise SystemExit(main())
