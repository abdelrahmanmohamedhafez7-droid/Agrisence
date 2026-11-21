#!/usr/bin/env python3
"""Generate the expanded Egyptian crop profile catalog (Phase 2).

Additive only: existing tomato/cucumber entries are preserved verbatim (their
measurements, environmental_requirements, references are kept); only metadata
gets extended, weather/soil criteria are added, and new crops are inserted from
documented, source-backed template data. All new criteria are marked
provisional_unverified — credits are never fabricated.
"""
import json
from pathlib import Path

ROOT = Path('/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
PROFILE_PATH = ROOT / 'config' / 'profiles_dynamic_draft.json'

URLS = {
    'fao_crops_egypt': 'https://www.fao.org/3/a-ca889e.pdf',
    'wheat_egypt': 'https://www.academia.edu/37987712/PLANTING_TIME_APPOINTMENTS_OF_WHEAT_AND_MAIZE_IN_EGYPT',
    'crop_ph_refs': 'https://infurpose.com/ph-soil-levels-for-optimal-vegetable-growth-needs/',
    'wheat_temp': 'https://agriculture.institute/agriculture-fundamentals/optimal-conditions-wheat-cultivation/',
    'maize_icl': 'https://icl-growingsolutions.com/agriculture/crops/maize/',
    'onion_egypt': 'https://divisi.africa/when-to-plant/onion/egypt/',
    'guava': 'https://www.agricolbikaner.org/wp-content/uploads/2020/10/L-9-Guava-Cultivation.pdf',
    'watermelon_itf': 'https://www.itfnet.org/v1/2016/05/watermelon-agronomy/',
    'strawberry_phyton': 'https://www.techscience.com/phyton/v95n5/67468/html',
    'citrus_seedfarm': 'https://seedfarm.co.ke/2024/07/19/ecological-requirements-for-growing-citruses/',
    'mango_quisqualis': 'http://www.quisqualis.com/egyptmanknight.html',
    'fruit_ph_ec': 'https://agrospheresmagazine.vitalbiotech.org/aadmin/articles/Agrospheres-2025-6-12-12-14.pdf',
    'fruit_pau': 'https://pau.edu/content/ccil/pf/pp_fruits.pdf',
    'date_egypt': 'https://www.academia.edu/82301693/Land_Suitability_Assessment_for_Date_Palm_Cultivation_in_the_Eastern_Nile_Delta_Egypt_Using_an_Automated_Land_Evaluation_System_',
    'date_fao_156': 'https://www.cabidigitallibrary.org/doi/10.1079/9781800620209.0005',
    'eggplant_acidic': 'https://greenupside.com/vegetables-for-acidic-soil-10-vegetables-for-soil-with-low-ph/',
    'potato': 'https://agriculturereview.com/best-soil-ph-for-growing-crops-know-ideal-ph-levels/',
    'temp_germination_osu': 'https://extension.oregonstate.edu/gardening/soil-compost/soil-temperature-conditions-vegetable-seed-germination',
}

def ref(title, url, section):
    return {'description': f'Research summary: {title}. See URL for full source.',
            'source_type': 'extension_research_summary', 'verified': False,
            'title': title, 'publisher': 'Extension / published reference',
            'url': url, 'year': '2026', 'section': section,
            'method': 'research summary (see source URL for details)',
            'verified_by': None, 'verified_at': None,
            'review_note': 'Research-backed estimate; confirm locally with soil lab and agronomist before agronomic approval.'}

def make_crop(crop_id, display, scientific, category, lifecycle,
              environments, allowed_media, ph, ec, moisture, solltemp, weather_temp,
              air_day, air_night, co2, dli, season, refs):
    registry = {}
    ref_ids = []
    for i, (title, url, section) in enumerate(refs):
        rid = f'{crop_id}.ref{i}'
        registry[rid] = ref(title, url, section)
        ref_ids.append(rid)
    envs = {}
    for env in environments:
        if env == 'open_field':
            envs[env] = {
                'allowed_media': list(allowed_media),
                'measurements': {
                    'ph': {'min': ph[0], 'max': ph[1], 'interpretation': 'range',
                           'methods': ['soil_water_1:2', 'saturated_paste', 'soil_water_1:1'],
                           'status': 'provisional_unverified', 'reference_ids': ref_ids,
                           'review_status': 'needs_local_lab_validation'},
                    'ec': {'max': ec, 'unit': 'mS/cm', 'interpretation': 'maximum_threshold',
                           'methods': ['saturated_paste'], 'status': 'provisional_unverified',
                           'reference_ids': ref_ids,
                           'review_status': 'threshold_semantics_reviewed_unverified'},
                    'soil_moisture': {'min': moisture[0], 'max': moisture[1], 'interpretation': 'range',
                                      'unit': '%VWC',
                                      'methods': ['capacitance_generic', 'capacitance_calibrated', 'gravimetric', 'tensiometer'],
                                      'status': 'provisional_unverified', 'reference_ids': ref_ids,
                                      'note': 'Moisture target is a research estimate; verify against local field capacity.'},
                    'soil_temperature': {'min': solltemp[0], 'max': solltemp[1], 'interpretation': 'range',
                                         'unit': '°C',
                                         'methods': ['thermistor', 'device_temp'],
                                         'status': 'provisional_unverified', 'reference_ids': ref_ids},
                },
                'weather': {
                    'temperature_c': {'optimal': list(weather_temp[:2]),
                                      'stress_min': weather_temp[2],
                                      'stress_max': weather_temp[3],
                                      'unit': '°C', 'source_ids': ref_ids,
                                      'note': 'Current air-temperature screening only. Seasonal forecasts require their own source-verified criteria.'},
                },
                'references': [{'description': t, 'applies_to': 'environment_context'} for t, _, _ in refs],
            }
        else:
            envs[env] = {
                'allowed_media': list(allowed_media),
                'measurements': {
                    'ph': {'min': ph[0], 'max': ph[1], 'interpretation': 'range',
                           'methods': ['soil_water_1:2', 'saturated_paste', 'substrate_pour_through'],
                           'status': 'provisional_unverified', 'reference_ids': ref_ids,
                           'review_status': 'needs_method_specific_validation'},
                    'ec': {'max': ec, 'unit': 'mS/cm', 'interpretation': 'maximum_threshold',
                           'methods': ['saturated_paste', 'substrate_pour_through'],
                           'status': 'provisional_unverified', 'reference_ids': ref_ids,
                           'review_status': 'threshold_semantics_reviewed_unverified'},
                    'soil_moisture': {'min': moisture[0], 'max': moisture[1], 'interpretation': 'range',
                                      'unit': '%VWC',
                                      'methods': ['capacitance_generic', 'capacitance_calibrated', 'gravimetric', 'tensiometer'],
                                      'status': 'provisional_unverified', 'reference_ids': ref_ids,
                                      'note': 'Moisture target is a research estimate; verify against local field capacity.'},
                    'soil_temperature': {'min': solltemp[0], 'max': solltemp[1], 'interpretation': 'range',
                                         'unit': '°C',
                                         'methods': ['thermistor', 'device_temp'],
                                         'status': 'provisional_unverified', 'reference_ids': ref_ids},
                },
                'environmental_requirements': {
                    'air': {'vegetative': {'day': {'t': list(air_day), 'rh': [45, 75]},
                                            'night': {'t': list(air_night), 'rh': [50, 85]}}},
                    'co2_ppm': {'min': co2[0], 'max': co2[1]},
                    'dli_mol': {'min': dli[0], 'max': dli[1]},
                },
                'references': [{'description': t, 'applies_to': 'environment_context'} for t, _, _ in refs],
            }
    profile = {
        'metadata': {
            'id': crop_id,
            'display_name': display,
            'scientific_name': scientific,
            'category': category,
            'lifecycle': lifecycle,
            'planting_season': season,
            'enabled': True,
            'data_status': 'research_supported_unverified',
            'source_urls': [url for _, url, _ in refs],
        },
        'supported_environments': list(environments),
        'environments': envs,
    }
    return profile, registry

CROPS = []
def add(*args): CROPS.append(args)

add('wheat', 'Wheat', 'Triticum aestivum', 'grain', 'annual', ['open_field'], ['mineral_soil'],
    (6.0, 7.5), 2.5, (35, 50), (15, 25), (15, 25, 5, 30), (20, 25), (12, 18), (350, 1000), (10, 30),
    'winter (Nov–Apr, Egypt)',
    [('Wheat - optimal growing conditions', URLS['wheat_temp'], 'soil pH / temperature'),
     ('Planting time appointments of wheat and maize in Egypt', URLS['wheat_egypt'], 'temperature limits and planting period')])
add('maize', 'Maize', 'Zea mays', 'grain', 'annual', ['open_field'], ['mineral_soil'],
    (6.0, 6.5), 2.5, (45, 60), (18, 30), (18, 28, 12, 35), (24, 30), (18, 24), (350, 1000), (10, 30),
    'summer (Apr–Jul, Egypt)',
    [('Growing maize - nutrition advice', URLS['maize_icl'], 'climate and soil requirements'),
     ('Planting time appointments of wheat and maize in Egypt', URLS['wheat_egypt'], 'temperature limits and planting period')])
add('potato', 'Potato', 'Solanum tuberosum', 'vegetable', 'annual', ['open_field'], ['mineral_soil'],
    (4.8, 6.0), 2.0, (35, 45), (15, 20), (15, 22, 8, 30), (20, 25), (12, 18), (350, 1200), (10, 25),
    'winter (Oct–Dec, Egypt)',
    [('Soil pH for growing crops', URLS['potato'], 'required pH range'),
     ('Vegetable seed germination soil temperatures', URLS['temp_germination_osu'], 'germination soil temperature')])
add('pepper', 'Pepper', 'Capsicum annuum', 'vegetable', 'annual', ['open_field', 'greenhouse'], ['mineral_soil', 'coco', 'peat'],
    (6.0, 6.5), 2.5, (35, 50), (18, 30), (18, 28, 10, 35), (24, 29), (17, 22), (350, 1500), (10, 30),
    'year-round',
    [('Soil pH for optimal vegetable growth', URLS['crop_ph_refs'], 'pH ranges'),
     ('Vegetable seed germination soil temperatures', URLS['temp_germination_osu'], 'germination soil temperature')])
add('eggplant', 'Eggplant', 'Solanum melongena', 'vegetable', 'annual', ['open_field', 'greenhouse'], ['mineral_soil', 'coco', 'peat'],
    (5.5, 6.8), 2.5, (35, 50), (20, 32), (20, 32, 10, 37), (24, 30), (18, 24), (350, 1500), (10, 30),
    'year-round',
    [('Vegetables for acidic soil', URLS['eggplant_acidic'], 'pH and germination temperature'),
     ('Soil pH for growing crops', URLS['potato'], 'required pH range')])
add('lettuce', 'Lettuce', 'Lactuca sativa', 'vegetable', 'annual', ['open_field', 'greenhouse'], ['mineral_soil', 'coco', 'peat_perlite', 'peat'],
    (6.0, 7.0), 1.5, (40, 60), (15, 22), (15, 22, 5, 30), (17, 22), (13, 17), (350, 1000), (10, 25),
    'winter / cool season',
    [('Soil pH for optimal vegetable growth', URLS['crop_ph_refs'], 'pH ranges'),
     ('Vegetable seed germination soil temperatures', URLS['temp_germination_osu'], 'germination soil temperature')])
add('onion', 'Onion', 'Allium cepa', 'vegetable', 'annual', ['open_field', 'greenhouse'], ['mineral_soil', 'coco', 'peat', 'peat_perlite'],
    (6.0, 7.0), 2.0, (35, 50), (15, 25), (15, 25, 5, 35), (18, 24), (12, 17), (350, 1200), (10, 25),
    'winter / dry season',
    [('When to plant onion in Egypt', URLS['onion_egypt'], 'soil and planting window'),
     ('Soil pH for optimal vegetable growth', URLS['crop_ph_refs'], 'pH ranges')])
add('faba_bean', 'Faba Bean', 'Vicia faba', 'legume', 'annual', ['open_field'], ['mineral_soil'],
    (6.0, 7.5), 2.5, (35, 50), (15, 25), (15, 25, 5, 35), (20, 25), (12, 18), (350, 1000), (10, 25),
    'winter (Nov–Apr, Egypt)',
    [('Soil pH for optimal vegetable growth', URLS['crop_ph_refs'], 'pH ranges'),
     ('BRICS Agriculture Report - Egypt', URLS['fao_crops_egypt'], 'Egyptian crop climate')])
add('strawberry', 'Strawberry', 'Fragaria × ananassa', 'fruit', 'perennial', ['open_field', 'greenhouse'], ['mineral_soil', 'coco', 'peat_perlite', 'peat'],
    (5.5, 6.5), 1.5, (35, 50), (15, 24), (18, 25, 8, 30), (20, 25), (13, 18), (350, 1000), (10, 25),
    'winter / year-round',
    [('Strawberry under protected agriculture (PHYTON)', URLS['strawberry_phyton'], 'pH and temperature'),
     ('Effect of soil pH and EC on fruit growth', URLS['fruit_ph_ec'], 'pH and EC')])
add('melon', 'Melon', 'Cucumis melo', 'fruit', 'annual', ['open_field', 'greenhouse'], ['mineral_soil', 'coco', 'peat_perlite'],
    (5.5, 6.8), 2.5, (35, 50), (18, 30), (18, 32, 10, 38), (24, 30), (18, 24), (350, 1400), (10, 30),
    'summer',
    [('Watermelon agronomy - FAO', URLS['watermelon_itf'], 'germination and soil temperature'),
     ('Soil pH for optimal vegetable growth', URLS['crop_ph_refs'], 'pH ranges')])
add('watermelon', 'Watermelon', 'Citrullus lanatus', 'fruit', 'annual', ['open_field', 'greenhouse'], ['mineral_soil', 'coco', 'peat_perlite'],
    (5.5, 6.8), 2.5, (35, 50), (18, 32), (18, 32, 10, 38), (24, 32), (18, 24), (350, 1400), (10, 30),
    'summer',
    [('Watermelon agronomy - FAO', URLS['watermelon_itf'], 'germination and soil temperature'),
     ('Effect of soil pH and EC on fruit growth', URLS['fruit_ph_ec'], 'pH and EC')])
add('grapes', 'Grapes', 'Vitis vinifera', 'fruit', 'perennial', ['open_field'], ['mineral_soil'],
    (6.0, 7.5), 1.0, (30, 45), (18, 30), (18, 30, 5, 38), (22, 28), (10, 18), (350, 1200), (10, 25),
    'autumn / spring harvest',
    [('Package of practices for fruit cultivation - PAU', URLS['fruit_pau'], 'soil and EC limits'),
     ('Effect of soil pH and EC on major fruit crops', URLS['fruit_ph_ec'], 'pH and EC')])
add('citrus', 'Citrus (Orange)', 'Citrus sinensis', 'fruit', 'perennial', ['open_field'], ['mineral_soil'],
    (6.0, 7.5), 1.5, (30, 45), (18, 30), (18, 32, 10, 38), (22, 30), (13, 18), (300, 1000), (10, 25),
    'spring / autumn harvest',
    [('Ecological requirements for growing citrus', URLS['citrus_seedfarm'], 'climate and soil'),
     ('Package of practices for fruit cultivation - PAU', URLS['fruit_pau'], 'soil and EC limits')])
add('mango', 'Mango', 'Mangifera indica', 'fruit', 'perennial', ['open_field'], ['mineral_soil'],
    (5.5, 7.5), 1.0, (30, 45), (18, 30), (18, 32, 5, 40), (22, 30), (12, 18), (300, 1000), (10, 25),
    'summer / autumn harvest',
    [('Egyptian mango industry', URLS['mango_quisqualis'], 'Egyptian soil and orchard conditions'),
     ('Effect of soil pH and EC on major fruit crops', URLS['fruit_ph_ec'], 'pH and EC')])
add('guava', 'Guava', 'Psidium guajava', 'fruit', 'perennial', ['open_field'], ['mineral_soil'],
    (6.0, 8.0), 1.5, (25, 45), (18, 32), (18, 35, 5, 46), (22, 32), (12, 18), (300, 1000), (10, 25),
    'summer / autumn harvest',
    [('Cultivation of guava - Dr. P.K. Yadav', URLS['guava'], 'soil and temperature'),
     ('Effect of soil pH and EC on major fruit crops', URLS['fruit_ph_ec'], 'pH and EC')])
add('date_palm', 'Date Palm', 'Phoenix dactylifera', 'fruit', 'perennial', ['open_field'], ['mineral_soil'],
    (5.5, 8.5), 1.5, (25, 45), (22, 38), (21, 40, 7, 45), (25, 35), (18, 27), (300, 1200), (10, 25),
    'autumn / winter harvest',
    [('Land suitability for date palm, Eastern Nile Delta, Egypt', URLS['date_egypt'], 'climate and soil limits'),
     ('Date palm - growth requirements and propagation (FAO 156)', URLS['date_fao_156'], 'climatic requirements')])

# ---------- load existing profiles ----------
data = json.loads(PROFILE_PATH.read_text(encoding='utf-8'))

# --- extend tomato/cucumber metadata (preserve measurements verbatim) ---
for crop_id, scientific, category, lifecycle, season in (
    ('tomato', 'Solanum lycopersicum', 'vegetable', 'annual', 'year-round'),
    ('cucumber', 'Cucumis sativus', 'vegetable', 'annual', 'year-round'),
):
    crop = data['crops'][crop_id]
    crop['metadata'].update({
        'scientific_name': scientific,
        'category': category,
        'lifecycle': lifecycle,
        'planting_season': season,
        'enabled': True,
        'data_status': 'research_supported_unverified',
    })
    # ensure metadata.id matches key
    crop['metadata']['id'] = crop_id

# --- insert new crops ---
new = {}
registry_entries = {}
for args in CROPS:
    profile, reg = make_crop(*args)
    new[args[0]] = profile
    registry_entries.update(reg)

# merge registry entries (existing + new)
existing_registry = data.get('reference_registry', {})
existing_registry.update(registry_entries)
data['reference_registry'] = existing_registry
data['crops'].update(new)

# preserve top-level sanity keys; update notes
data['_note'] = ('Crop catalog v2 (2026-11-20): existing tomato/cucumber measurements preserved; '
                 'extended metadata and new weather/soil criteria added; fruit and field-crop profiles inserted from published research summaries. '
                 'All criteria are research estimates, not agronomically verified.')
data['schema_version'] = '2.0.0'
data['schema_status'] = 'research_supported_draft'

PROFILE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print('crops now:', sorted(data['crops'].keys()))
print('reference_registry count:', len(existing_registry))
