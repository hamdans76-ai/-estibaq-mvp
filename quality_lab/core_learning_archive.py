"""Local lab archive only. Never load untrusted serialized models."""
from pathlib import Path
import json, re, hashlib
import joblib
from tempfile import TemporaryDirectory

def archive(root, version, result):
    if not isinstance(version,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',version):
        raise ValueError('invalid version')
    if result['registry'].candidate!=version:
        raise ValueError('candidate mismatch')
    root=Path(root)
    root.mkdir(parents=True,exist_ok=True)
    target=root/version
    target.mkdir(exist_ok=False)
    try:
        with TemporaryDirectory(dir=target) as temp:
            model=Path(temp)/'model.joblib'
            joblib.dump(result['model'],model)
            digest=hashlib.sha256(model.read_bytes()).hexdigest()
            manifest=dict(version=version,sha256=digest,holdout_id=result['holdout_id'],baseline=result['baseline'],candidate=result['candidate'],status=result['registry'].status)
            meta=Path(temp)/'manifest.json'
            meta.write_text(json.dumps(manifest,sort_keys=True,allow_nan=False),encoding='utf-8')
            model.replace(target/'model.joblib')
            meta.replace(target/'manifest.json')
    except Exception:
        for name in ('model.joblib','manifest.json'):
            (target/name).unlink(missing_ok=True)
        target.rmdir()
        raise
    return manifest
