"""Read-only probe: does the accepted rule authorize ventilation at night, and why?

No production code, profile or existing test is modified. Imports the accepted
Rule 3 module and asks it the same question at several local hours.
"""
import json
from datetime import datetime, timedelta, timezone

import rules.rule3_dynamic as rule3
from rules.common import Reading
from services.vent_controller import _profile_targets_for_daypart

profile = json.load(open('config/profiles_dynamic_draft.json'))
stage_air = profile['crops']['cucumber']['environments']['greenhouse'][
    'environmental_requirements']['air']['fruiting']

rows = []
for hour in (2, 6, 12, 17, 18, 22):
    dt = datetime(2026, 6, 15, hour, 0, tzinfo=timezone.utc)
    tgt = _profile_targets_for_daypart(stage_air, dt)
    rows.append({'local_hour': hour, 'daypart': tgt['daypart'],
                 'target_t': tgt['t'], 'target_rh': tgt['rh']})
print('DAYPART_RESOLUTION ' + json.dumps(rows))

def ask(hour, inside, outside, label):
    when = datetime(2026, 6, 15, hour, 0, tzinfo=timezone.utc)
    r = rule3.assess_greenhouse(
        crop='cucumber', stage='fruiting', local_dt=when,
        air_t=Reading(inside, '°C', timestamp=when - timedelta(seconds=30)),
        air_rh=Reading(65.0, '%RH', timestamp=when - timedelta(seconds=30)),
        outside_t=Reading(outside, '°C', timestamp=when - timedelta(seconds=30)),
        outside_rh=Reading(60.0, '%RH', timestamp=when - timedelta(seconds=30)),
        forecast=None, now=when)
    actions = [a for a in (r.details.get('actions') or [])
               if isinstance(a, dict) and a.get('device') == 'window']
    return {'label': label, 'local_hour': hour, 'daypart': rule3.daypart(when),
            'inside_c': inside, 'outside_c': outside,
            'status': r.status, 'rule3_reasons': list(r.reasons)[:4],
            'window_actions': actions[:2],
            'targets': (r.details.get('targets'))}

cases = [
    ask(22, 30.0, 18.0, 'night, hot inside, cold outside'),
    ask(2,  30.0, 18.0, 'deep night, hot inside, cold outside'),
    ask(12, 30.0, 18.0, 'daytime control, identical readings'),
    ask(22, 20.0, 18.0, 'night, inside in band'),
]
print('RULE3_NIGHT ' + json.dumps(cases, default=str))
