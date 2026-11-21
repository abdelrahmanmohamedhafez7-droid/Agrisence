"""Read-only runtime dependency gate for the ten authoritative user workflows.

This file validates order; editing the JSON graph alone does not install or
activate unknown implementation modules. An unrecognized graph fails closed.
"""
from __future__ import annotations

import json
from pathlib import Path

GRAPH_PATH = Path(__file__).resolve().parents[1]/'config'/'workflow_graph.json'
CROPS = ('tomato','cucumber')
SCENARIOS=('recommend_crop','plant_selected_crop','monitor_existing_crop')
ENVIRONMENTS=('open_field','greenhouse')
KNOWN={'rule1','rule2','weather_context','greenhouse_observations',
       'climate_model','rule3','rule4','disease_model','rule5'}

# Rule 2 requires Rule 1. Rule 3 requires the climate model (six cadenced readings).
# Rule 4 is INDEPENDENT: it runs on its own irrigation inputs (moisture, tank level,
# dose config and state supplied by the caller) and never requires the climate
# model or Rule 3. Disease model must precede Rule 5.
MANDATORY_EDGES={
    'rule2':{'rule1'},
    'rule3':{'climate_model'},
    'rule5':{'disease_model'},
}


class WorkflowGraphError(ValueError):pass


def validate_graph(graph:dict) -> dict:
    if not isinstance(graph,dict) or graph.get('schema_version')!='1.0':
        raise WorkflowGraphError('Unsupported workflow graph schema')
    plans=graph.get('plans')
    if not isinstance(plans,dict):raise WorkflowGraphError('No plans supplied')
    expected={f'{env}:{scenario}' for env in ENVIRONMENTS for scenario in SCENARIOS}
    if set(plans)!=expected:raise WorkflowGraphError('Workflow plan set must exactly cover both environments and three scenarios')
    for key,plan in plans.items():
        seq=plan.get('sequence')
        if not isinstance(seq,list) or not seq or len(seq)!=len(set(seq)) or not set(seq)<=KNOWN:
            raise WorkflowGraphError(f'Invalid node sequence in {key}')
        env,scenario=key.split(':')
        # The graph is an executable routing contract, not just documentation.
        # Reject misplaced environment nodes before a user can activate an
        # incompatible editable graph. The nodes themselves are data-optional.
        if env == 'open_field' and 'greenhouse_observations' in seq:
            raise WorkflowGraphError(f'Open field cannot include greenhouse observations: {key}')
        if env == 'open_field' and 'weather_context' not in seq:
            raise WorkflowGraphError(f'Open field must declare the weather context: {key}')
        if env == 'greenhouse' and scenario != 'monitor_existing_crop' and 'greenhouse_observations' not in seq:
            raise WorkflowGraphError(f'Greenhouse pre-planting must declare environmental observations: {key}')
        if scenario=='recommend_crop' or scenario=='plant_selected_crop':
            if any(n in seq for n in ('climate_model','rule3','rule4','disease_model','rule5')):
                raise WorkflowGraphError(f'Forbidden control/disease nodes during preplanting: {key}')
            if not {'rule1','rule2'}<=set(seq):
                raise WorkflowGraphError('Preplanting requires Rule 1 followed by Rule 2')
        else:
            if not {'disease_model','rule5'}<=set(seq):
                raise WorkflowGraphError(f'Monitoring requires optional disease branch: {key}')
            if env=='open_field' and any(n in seq for n in ('climate_model','rule3','rule4','greenhouse_observations')):
                raise WorkflowGraphError('Open field cannot invoke greenhouse control')
            if env=='greenhouse' and not {'climate_model','rule3'}<=set(seq):
                raise WorkflowGraphError('Greenhouse monitoring must declare the climate-model/Rule 3 branch; Rule 4 is an optional independent branch')
        for node in seq:
            needed=MANDATORY_EDGES.get(node,set())
            for before in needed:
                if before in seq and seq.index(before)>seq.index(node):
                    raise WorkflowGraphError(f'Dependency order violation in {key}: {before} -> {node}')
                if before not in seq:
                    raise WorkflowGraphError(f'Dependency missing in {key}: {before} -> {node}')
    return {'valid':True,'plans_validated':len(plans),'no_automatic_actuators':True}


def load_graph():
    try:data=json.loads(GRAPH_PATH.read_text(encoding='utf-8'))
    except (OSError,ValueError) as exc:raise WorkflowGraphError('Unable to load workflow graph') from exc
    validate_graph(data)
    return data


def plan_for(environment:str,scenario:str):
    return load_graph()['plans'][f'{environment}:{scenario}']['sequence']
