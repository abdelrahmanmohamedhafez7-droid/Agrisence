"""Outdoor stress screening is explicitly separate from crop suitability certification."""
from datetime import datetime, timezone
import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from api.app import app
from services.outdoor_weather_screening import screen_outdoor_weather


def test_hot_tomato_and_cucumber_cannot_be_automatically_approved():
    r = screen_outdoor_weather({'air_temperature_c': 40}, ['tomato','cucumber'])
    assert r['weather_suitability_score_calculated'] is False
    assert r['planting_clearance_authorized'] is False
    assert all('potential_heat_stress' in item['risks'] for item in r['crop_screening'].values())


def test_missing_weather_and_unknown_crop_are_honest():
    assert screen_outdoor_weather(None,['tomato'])['status'] == 'insufficient_data'
    assert screen_outdoor_weather({'air_temperature_c':25}, ['not-a-real-crop'])['crop_screening']['not-a-real-crop']['status']=='not_configured'
    # Known crops are now screened against literature-derived triggers (advisory only).
    assert screen_outdoor_weather({'air_temperature_c':25}, ['pepper'])['crop_screening']['pepper']['status']=='no_single_reading_stress_flag'


@pytest.mark.parametrize('value', [float('nan'), True, '25', 100, -100])
def test_bad_temperature_rejected(value):
    with pytest.raises(ValueError):screen_outdoor_weather({'air_temperature_c':value}, ['tomato'])


def test_unified_preplanting_marks_weather_advisory_and_keeps_rule2_original():
    c=TestClient(app)
    req={'environment':'open_field','scenario':'recommend_crop',
         'soil':{'timestamp':datetime.now(timezone.utc).isoformat(),'measurements':{'ph':6.2,'ec':1200}},
         'weather':{'air_temperature_c':38,'timestamp':datetime.now(timezone.utc).isoformat()}}
    r=c.post('/api/v1/workflow/evaluate',json=req)
    assert r.status_code==200,r.text
    result=r.json()
    assert result['outdoor_weather_risk_screen']['status']=='qualitative_literature_screening_only'
    assert result['outdoor_weather_risk_screen']['crop_screening']['tomato']['risks']==['potential_heat_stress']
    # Weather is now scored in the crop criterion (advisory); it still does not certify planting.
    assert result['weather_scored'] is True
    assert result['planting_clearance']['authorized'] is False
    assert result['pre_planting']['results']['rule2']['ranked_crops']


def test_partial_combined_advisory_uses_soil_and_weather_without_fake_score():
    from services.outdoor_weather_screening import provisional_combined_ranking
    soil=[{'crop_id':'tomato','score':85,'coverage_pct':100,'status':'suitable_per_available'},
          {'crop_id':'cucumber','score':80,'coverage_pct':100,'status':'suitable_per_available'}]
    screen={'status':'qualitative_literature_screening_only','crop_screening':{
        'tomato':{'status':'risk_flags_present','risks':['potential_heat_stress']},
        'cucumber':{'status':'no_single_reading_stress_flag','risks':[]}}}
    ranked=provisional_combined_ranking(soil,screen)
    assert ranked['candidate_crops'][0]['crop']=='cucumber'
    assert ranked['candidate_crops'][1]['soil_score']==85
    assert ranked['weather_suitability_scored'] is False
    assert ranked['no_final_crop_recommendation'] is True


def test_insufficient_weather_blocks_combined_ranking():
    from services.outdoor_weather_screening import provisional_combined_ranking
    ranked=provisional_combined_ranking([{'crop_id':'tomato'}],{'status':'insufficient_data'})
    assert ranked['candidate_crops']==[]
    assert ranked['no_final_crop_recommendation'] is True
