"""Temporary observation of real routed cucumber models; no prediction stubs."""
import json, hashlib, math
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import pytest
import api.app as api
from models.cucumber_prediction_pipeline import CucumberPredictionPipeline
from preprocessing.data_validator import DataValidator
from test_m3_b_rule3_end_to_end import _fresh_client, _scope, _ingest, _assert_forecast_reaches_rule3, _assert_rule3_non_executable


def test_controlled_actual_cucumber_inference(tmp_path, monkeypatch):
    times=[datetime(2026,6,1,12,0,tzinfo=timezone.utc)] * 4
    humidity_levels=iter((50.0,65.0,85.0,95.0))
    original=CucumberPredictionPipeline.predict
    traces=[]
    def observed(self, readings):
        assert self.is_loaded and self.models and self.manifest
        trace={'history':[{k:(v.isoformat() if isinstance(v,datetime) else v) for k,v in row.items()} for row in readings], 'model_outputs':{}}
        feature_impl=CucumberPredictionPipeline._feature_vector
        def feature_spy(window, timestamp):
            features=feature_impl(window,timestamp)
            trace['features']=features.tolist()[0]
            return features
        with monkeypatch.context() as scoped:
            scoped.setattr(CucumberPredictionPipeline,'_feature_vector',staticmethod(feature_spy))
            for target in ('Tair','RHair'):
                trace['model_outputs'][target]={}
                for name,model in self.models[target].items():
                    implementation=model.predict
                    def observe(*args,_call=implementation,_target=target,_name=name,**kw):
                        result=_call(*args,**kw)
                        trace['model_outputs'][_target][_name]=float(result[0])
                        return result
                    scoped.setattr(model,'predict',observe)
            result=original(self,readings)
        trace['result']=result
        trace['model_path']=str(self.model_path)
        trace['manifest_hash']=hashlib.sha256(self.model_path.read_bytes()).hexdigest()
        trace['artifact_paths']={target:{name:str(self.model_path.parent/'cucumber_models'/self.manifest['targets'][target][name]) for name in ('lightgbm','xgboost','extratrees')} for target in ('Tair','RHair')}
        window=np.asarray(DataValidator().validate(readings),dtype=np.float64)
        timestamp=readings[-1]['timestamp'];timestamp=datetime.fromisoformat(timestamp.replace('Z','+00:00')) if isinstance(timestamp,str) else timestamp
        hour=timestamp.hour+timestamp.minute/60.0
        centered=np.arange(6,dtype=float)-2.5;mean=window.mean(axis=0)
        expected=np.concatenate([window.flatten(),[math.sin(2*math.pi*hour/24),math.cos(2*math.pi*hour/24)],window[-1]-window[-2],window[-1]-window[-4],window[-1]-window[0],mean,window.std(axis=0),((window-mean)*centered[:,None]).sum(axis=0)/(centered**2).sum()])
        assert expected.shape==(122,) and np.allclose(expected,trace['features'],rtol=0,atol=1e-12)
        for target,current,pred in [('Tair','Current_Tair','Predicted_Tair'),('RHair','Current_Rhair','Predicted_Rhair')]:
            values=list(trace['model_outputs'][target].values());assert len(values)==3
            reconstructed=result[current]+sum(values)/3
            assert math.isfinite(result[pred]) and result[pred]==pytest.approx(reconstructed,rel=0,abs=1e-10)
            trace['reconstructed_'+target]=reconstructed
        traces.append(trace)
        return result
    monkeypatch.setattr(CucumberPredictionPipeline,'predict',observed)
    client=_fresh_client(tmp_path,monkeypatch)
    for now in times:
        monkeypatch.setattr(api,'_now_utc',lambda now=now:now)
        farm,plot=_scope('causal-cucumber')
        base_humidity=next(humidity_levels)
        for i in range(6):
            payload={"Tair":23.5+0.1*i,"Rhair":base_humidity+0.1*i,"CO2air":435,"VentLee":0,"Ventwind":0,"timestamp":(now-timedelta(minutes=25)+timedelta(minutes=5*i)).isoformat(),"external":{"Tout":18.5,"Rhout":82.0,"Windsp":2.5,"Rain":0,"Iglob":100},"farm":farm,"plot":plot}
            response=client.post('/api/v1/readings',json=payload);assert response.status_code==200,response.text
        r=client.post('/api/v1/cycle',json={'crop':'cucumber','stage':'vegetative','farm':farm,'plot':plot})
        assert r.status_code==200,r.text
        body=r.json();assert body['status']=='completed';p=body['prediction'];t=traces[-1]
        assert t['history'][-1]['timestamp']==now.isoformat()
        assert p==t['result'] and p['Current_Tair']==24.0 and p['Current_Rhair']==pytest.approx(base_humidity+0.5)
        assert api.crop_router.get_pipeline('cucumber').__class__ is CucumberPredictionPipeline
        assert p['input_diagnostics']['crop_model']=='cucumber_ensemble_v1_native' and p['input_diagnostics']['feature_count']==122
        _assert_forecast_reaches_rule3(body,p);assert body['scope']=={'farm':farm,'plot':plot};_assert_rule3_non_executable(body)
        print('OBSERVATION='+json.dumps({'clock':now.isoformat(),'farm':farm,'plot':plot,'trace':t,'rule3_forecast':body['decisions']['results']['rule3']['details']['forecast']},sort_keys=True),flush=True)
    assert len(traces)==len(times)
