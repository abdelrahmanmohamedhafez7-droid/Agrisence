"""Stable FastAPI boundary for Flutter and for simulation team.
All Rule 3/4 commands are non-executing proposals: no hardware writes occur here.
"""
from __future__ import annotations
import logging
import os
from fastapi import FastAPI, File, Form, UploadFile, HTTPException, Body
from starlette.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict
from typing import Any
from .registry import select_model, manifest, RegistryError
from .images import read_upload, image_guidance, InvalidImage, MAX_FILE_BYTES
from .adapters import predict, ModelUnavailable, PredictionContractError
from .rules_bridge import evaluate_disease_prediction, evaluate_rule, guidance_coverage, RuleInputError
from .component_registry import ComponentError
from .component_lifecycle import status as components_status

logger=logging.getLogger(__name__)
app=FastAPI(title='AgriSense Integration API',version='1.0.0',
            description='AI diseases + Rules 1-5; climate models 3/4 deferred. Hardware is not activated.')
# Optional explicitly allowed Flutter Web origins (no wildcard or credentials).
_origins=[o.strip() for o in os.getenv('AGRISENSE_CORS_ORIGINS','').split(',') if o.strip()]
if _origins:
    app.add_middleware(CORSMiddleware,allow_origins=_origins,allow_methods=['GET','POST'],
                       allow_headers=['Content-Type'],allow_credentials=False)

class RulePayload(BaseModel):
    model_config=ConfigDict(extra='allow')
    crop_type: str
    setting: str = 'greenhouse'
    stage: str|None = None
    now: str|None = None
    readings: dict[str,Any] = {}
    context: dict[str,Any] = {}
    prediction: dict[str,Any]|None = None

@app.get('/health')
def health():
    # Not a claim that all optional runtime packages/models have loaded.
    return {'service':'agrisense-integration','status':'api_running',
            'climate_models':'deferred','real_device_commands_enabled':False,
            'note':'api_running does not guarantee YOLO/model loading or validated agronomic guidance'}

@app.get('/api/v1/models')
def models():
    return manifest()

@app.get('/api/v1/components')
def components():
    return components_status()

@app.get('/api/v1/guidance/coverage')
def coverage():
    return {'guidance':guidance_coverage(),
            'note':'Absent guidance or reviewed=false MUST NOT be represented as approved.'}

@app.get('/api/v1/image-guidance/{crop_type}')
def get_image_guidance(crop_type:str):
    try:return image_guidance(crop_type)
    except ValueError as exc:raise HTTPException(422, str(exc)) from exc

class DiseaseComponentUnavailable(HTTPException):
    """Known unavailable disease model, distinct from contract/internal errors."""


@app.post('/api/v1/disease/predict')
async def disease_predict(
    file: UploadFile = File(...),
    crop_type: str = Form(...),
    stage: str | None = Form(None),
    setting: str = Form('greenhouse'),
    model_version: str | None = Form(None),
):
    try:
        if setting not in ('open_field','greenhouse'):
            raise ValueError('setting must be greenhouse or open_field')
        _,selected_entry=select_model(crop_type,model_version)
    except (ValueError, RegistryError) as exc:
        raise HTTPException(422,str(exc)) from exc
    if file.content_type not in ('image/jpeg','image/png','application/octet-stream'):
        raise HTTPException(415,'Content type must be image/jpeg or image/png')
    data=await file.read(MAX_FILE_BYTES+1)
    try:
        image,image_info=await run_in_threadpool(read_upload,data)
    except InvalidImage as exc:
        raise HTTPException(422,str(exc)) from exc
    try:
        result=await run_in_threadpool(predict,crop_type,image,model_version)
        guidance=evaluate_disease_prediction(result,stage=stage,setting=setting)
    except ModelUnavailable as exc:
        raise DiseaseComponentUnavailable(503, str(exc)) from exc
    except (RegistryError,PredictionContractError,ComponentError) as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        logger.exception('Disease inference failed for crop=%s',crop_type)
        raise HTTPException(503,'Model inference failed; check server logs and checkpoint compatibility') from exc
    return {'prediction':result,'image_validation':image_info,'rule_5':guidance,
            'limitations':['Experimental classification, not a confirmed diagnosis.',
                           'Guidance reviewed=false is not specialist-approved.',
                           'No pesticide, fertilizer dose, or device actuation is generated from image predictions.',
                           'Model release status: '+selected_entry.get('release_status','development_only')+'. Not a guarantee of diagnosis.']}

@app.post('/api/v1/rules/{rule_number}/evaluate')
def rule_evaluate(rule_number:int, body:RulePayload):
    try:
        return evaluate_rule(rule_number,body.model_dump(exclude_none=True))
    except ComponentError as exc:
        raise HTTPException(503,str(exc)) from exc
    except (RuleInputError, ValueError, RegistryError) as exc:
        raise HTTPException(422,str(exc)) from exc
    except Exception as exc:
        logger.exception('Rule %d evaluation error',rule_number)
        raise HTTPException(500,'Rule execution failed; see logs') from exc

@app.post('/api/v1/simulation/evaluate')
def simulation_evaluate(body: list[dict] = Body(...)):
    """Stateless, advisory batch interface; caller owns simulation state/time and device handling."""
    if len(body)>100:raise HTTPException(422,'Maximum 100 steps per batch')
    results=[]
    for i,item in enumerate(body):
        if not isinstance(item,dict) or not isinstance(item.get('rule_number'),int):
            raise HTTPException(422,f'Invalid batch item at index {i}')
        try:
            result=evaluate_rule(item['rule_number'],item.get('payload') or {})
        except ComponentError as exc:
            raise HTTPException(503,f'batch[{i}]: {exc}') from exc
        except (RuleInputError, ValueError, RegistryError) as exc:
            raise HTTPException(422,f'batch[{i}]: {exc}') from exc
        results.append({'step':i,'rule_number':item['rule_number'],'result':result})
    return {'results':results,'device_actions_executed':False,
            'state_management':'caller_owned','climate_models':'deferred_not_connected'}
