"""Keep source weights and inference policies unchanged. Normalize only at integration boundary."""
from __future__ import annotations
from functools import lru_cache
import importlib.util
import math
import os
import re
import sys
import threading
from pathlib import Path

from .registry import select_model, ensure_artifact, artifact_path, RegistryError

class ModelUnavailable(RuntimeError):
    pass

class PredictionContractError(RuntimeError):
    pass

_LOADER_LOCK = threading.Lock()

def _configure_cpu_threads():
    """Bound CPU thread oversubscription in small API containers.
    Override with AGRISENSE_TORCH_THREADS, or leave default at 2.
    """
    import torch
    requested=os.getenv('AGRISENSE_TORCH_THREADS','2')
    try:
        count=int(requested)
        if not 1<=count<=64:
            raise ValueError('AGRISENSE_TORCH_THREADS must be between 1 and 64')
    except (TypeError,ValueError) as exc:
        raise RuntimeError('Invalid AGRISENSE_TORCH_THREADS') from exc
    if torch.get_num_threads()!=count:
        torch.set_num_threads(count)


class CucumberAdapter:
    """Wrap original YOLO+EfficientNet fusion; never swap in classifier-only fallback."""
    def __init__(self, entry):
        _configure_cpu_threads()
        ensure_artifact(entry['weights'],entry['weights_sha256'])
        ensure_artifact(entry['detector'],entry['detector_sha256'])
        package_dir = artifact_path(entry['implementation']).parent
        original_module = package_dir / 'inference.py'
        if not original_module.is_file():
            raise RegistryError('Cucumber inference.py missing')
        try:
            import ultralytics  # noqa: F401; required for original YOLO logic
        except (ImportError, OSError) as exc:
            raise ModelUnavailable('Cucumber v1 needs ultralytics==8.4.192; install deployment requirements. No classifier-only fallback is permitted.') from exc
        # The supplied original uses a top-level absolute preprocessing import.
        # Load version-specific preprocessing under a unique name, temporarily alias
        # it only while executing inference.py; the global import lock prevents races.
        with _LOADER_LOCK:
            tag=entry['version'].replace('.','_').replace('-','_')
            preprocessing_path = package_dir / 'portable_preprocessing.py'
            pre_name=f'agrisense_cucumber_preprocess_{tag}'
            pre_spec=importlib.util.spec_from_file_location(pre_name,preprocessing_path)
            pre_module=importlib.util.module_from_spec(pre_spec)
            pre_spec.loader.exec_module(pre_module)
            old=sys.modules.get('portable_preprocessing')
            try:
                sys.modules['portable_preprocessing']=pre_module
                name=f'agrisense_cucumber_original_{tag}'
                spec=importlib.util.spec_from_file_location(name,original_module)
                module=importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
            finally:
                if old is None:
                    sys.modules.pop('portable_preprocessing',None)
                else:
                    sys.modules['portable_preprocessing']=old
        self._prediction_lock=threading.Lock()  # shared Ultralytics predictor is not assumed thread-safe
        self.pipeline=module.CucumberHybrid(package_dir=package_dir)
        if self.pipeline.classes != entry['classes']:
            raise PredictionContractError('Cucumber registry classes do not match checkpoint')

    def predict(self, image):
        with self._prediction_lock:
            return self.pipeline.predict(image)

class TomatoAdapter:
    """Extract the exact architecture/preprocessing from supplied Streamlit code."""
    def __init__(self, entry):
        _configure_cpu_threads()
        import json
        import torch
        from torchvision import models, transforms
        from torch import nn
        p=ensure_artifact(entry['weights'], entry['weights_sha256'])
        classes=json.loads(artifact_path(entry['class_names']).read_text(encoding='utf-8-sig'))
        if classes != entry['classes']:
            raise PredictionContractError('Tomato class order does not match registry')
        model=models.efficientnet_b0(weights=None)
        model.classifier[1]=nn.Linear(model.classifier[1].in_features,len(classes))
        state=torch.load(p,map_location='cpu',weights_only=True)
        model.load_state_dict(state,strict=True)
        self.model=model.eval()  # defaults to CPU; deterministic portable baseline
        self.classes=classes
        self.transform=transforms.Compose([
            transforms.Resize((224,224)),
            transforms.ToTensor(),
            transforms.Normalize([0.485,0.456,0.406],[0.229,0.224,0.225])
        ])
        self.version=entry['version']

    def predict(self,image):
        import torch
        x=self.transform(image).unsqueeze(0)
        with torch.inference_mode():
            probs=torch.softmax(self.model(x),dim=1)[0]
        val,idx=torch.max(probs,0)
        return {'predicted_class':self.classes[int(idx)],
                'confidence':float(val),
                'status':'accepted',
                'model_version':self.version}

class PythonPluginAdapter:
    """Only registered local model code; never download/execute remote model code.

    Plugin contract: create_adapter(entry) -> instance with predict(PIL.Image) -> dict.
    This is a trusted-code boundary; inspect teammates' Python source before installation.
    """
    def __init__(self, entry):
        import importlib.util
        impl = entry.get('implementation')
        impl_sha = entry.get('implementation_sha256')
        if not impl or not impl_sha:
            raise RegistryError('Plugin requires implementation and implementation_sha256')
        # Verify all declared binary inputs and Python plugin before executing it.
        ensure_artifact(entry['weights'], entry['weights_sha256'])
        for name in ('detector','class_names'):
            if name in entry:
                ensure_artifact(entry[name], entry[name+'_sha256'])
        source=ensure_artifact(impl, impl_sha)
        unique_name='agrisense_plugin_'+entry['version'].replace('.','_').replace('-','_')+'_'+impl_sha[:12]
        spec=importlib.util.spec_from_file_location(unique_name,source)
        if spec is None or spec.loader is None:
            raise ModelUnavailable('Cannot load registered model plugin')
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        factory=getattr(module,'create_adapter',None)
        if not callable(factory):
            raise PredictionContractError('Plugin must export create_adapter(entry)')
        self.implementation=factory(entry)
        if not callable(getattr(self.implementation,'predict',None)):
            raise PredictionContractError('Plugin adapter must implement predict(image)')
        self._prediction_lock=threading.Lock()

    def predict(self, image):
        with self._prediction_lock:
            return self.implementation.predict(image)

@lru_cache(maxsize=8)
def get_adapter(crop: str, version: str, sha: str):
    _, entry=select_model(crop,version)
    if entry['weights_sha256'] != sha:
        raise RegistryError('Registry changed during adapter load')
    adapter_type=entry.get('adapter_type', 'cucumber_hybrid_v1' if crop=='cucumber' else 'tomato_efficientnet_b0')
    if adapter_type=='cucumber_hybrid_v1' and crop=='cucumber':
        return CucumberAdapter(entry)
    if adapter_type=='tomato_efficientnet_b0' and crop=='tomato':
        return TomatoAdapter(entry)
    if adapter_type=='python_plugin_v1':
        return PythonPluginAdapter(entry)
    raise ModelUnavailable(f'Unsupported adapter_type for {crop}: {adapter_type}')

def normalize_rule_class(crop: str, raw_label: str) -> str:
    if crop=='tomato' and raw_label.startswith('Tomato___'):
        raw_label=raw_label[len('Tomato___'):]
    return re.sub(r'[^a-z0-9]+','_',raw_label.lower()).strip('_')

def predict(crop: str, image, version: str|None=None) -> dict:
    actual,entry=select_model(crop,version)
    model=get_adapter(crop,actual,entry['weights_sha256'])
    raw=model.predict(image)
    if not isinstance(raw,dict):
        raise PredictionContractError('Adapter must return a dictionary')
    if raw.get('status') not in ('accepted','classified','inconclusive'):
        raise PredictionContractError('Unexpected adapter status')
    if raw.get('model_version') != entry['version']:
        raise PredictionContractError('Model reported a different version than the registry')
    label=raw.get('predicted_class')
    if raw.get('status')=='inconclusive':
        # A2-R2-C central raw-provenance contract (R3-E sentinel binding):
        # validate the exposed raw label BEFORE serialization.  Permitted:
        # missing key, None, a string registered for this model, or the
        # 'Not Supported' sentinel bound to the EXACT approved frozen-model
        # identity (crop/registry key/public version/adapter type/
        # implementation path) — never by source-text occurrence.  Everything
        # else fails closed as PredictionContractError (route 503).
        # No coercion, no silent None.
        if label is not None:
            if not isinstance(label,str):
                raise PredictionContractError('Invalid model predicted_class for inconclusive result')
            if label not in entry['classes']:
                sentinel_ok=(label=='Not Supported'
                             and crop=='cucumber'
                             and actual=='v1'
                             and entry.get('version')=='cucumber-model-v1.0.0'
                             and entry.get('adapter_type')=='cucumber_hybrid_v1'
                             and entry.get('implementation')=='models/cucumber/v1/inference.py')
                if not sentinel_ok:
                    raise PredictionContractError('Unsupported raw predicted_class for inconclusive result')
        return {'crop_type':crop,'predicted_class':None,'raw_predicted_class':label,
                'rule_label':None,'confidence':0.0,'status':'inconclusive',
                'raw_status':raw['status'],'model_version':raw['model_version'],
                'model_registry_key':actual,
                'model_release_status':entry.get('release_status','development_only')}
    if label not in entry['classes']:
        raise PredictionContractError(f'Unexpected {crop} prediction class: {label!r}')
    conf=raw.get('confidence')
    if isinstance(conf,bool) or not isinstance(conf,(int,float)) or not math.isfinite(conf):
        raise PredictionContractError('Invalid model confidence')
    if entry['confidence_unit']=='percent':
        conf=float(conf)/100.0
    elif entry['confidence_unit']=='probability':
        conf=float(conf)
    else:
        raise PredictionContractError('Unknown confidence unit')
    if not 0<=conf<=1:
        raise PredictionContractError('Confidence out of range')
    return {'crop_type':crop,'predicted_class':label,
            'raw_predicted_class':label,
            'rule_label':normalize_rule_class(crop,label),
            'confidence':round(conf,6),'status':'classified',
            'raw_status':raw['status'],'model_version':raw['model_version'],
            'model_registry_key':actual,
            'model_release_status':entry.get('release_status','development_only')}
