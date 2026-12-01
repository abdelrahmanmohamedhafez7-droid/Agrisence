"""R25 finite global mapping probes; no physical authority or global closure claim.

The automaton proves static regex aliases do not select two different features
for one consumer. Separate independent source-oracle suites remain responsible
for whether those aliases are complete and semantically correct.
"""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from functools import lru_cache
import hashlib
import json
import re
from re import _constants, _parser
from unicodedata import category

import pytest

S3_CONSUMERS = (
    'rule4_simulation', 'greenhouse_request', 'irrigation', 'water_source',
    'pump_create', 'pump_transition', 'pump_policy', 'ventilation',
    'vent_lifecycle',
)
S3_ROW_COUNTS = {
    'rule4_simulation': 69,
    'greenhouse_request': 37,
    'irrigation': 65,
    'water_source': 29,
    'pump_create': 70,
    'pump_transition': 50,
    'pump_policy': 10,
    'ventilation': 134,
    'vent_lifecycle': 64,
}
S3_ALIAS_COUNTS = {
    'rule4_simulation': 71,
    'greenhouse_request': 133,
    'irrigation': 65,
    'water_source': 29,
    'pump_create': 70,
    'pump_transition': 50,
    'pump_policy': 10,
    'ventilation': 134,
    'vent_lifecycle': 64,
}
ALL_ALIAS_COUNTS = {
    'greenhouse_request': 133,
    'irrigation': 65,
    'nutrition': 36,
    'preplanting': 30,
    'pump_create': 70,
    'pump_policy': 10,
    'pump_transition': 50,
    'rule1': 207,
    'rule2': 3867,
    'rule3': 46,
    'rule4': 37,
    'rule4_simulation': 71,
    'texture': 6,
    'vent_lifecycle': 64,
    'ventilation': 134,
    'water_source': 29,
}
ALL_ALIAS_SHA256 = '77eb0ac28942539234f5388f79fc036104f227f40ee6bdc55e774dec1be7c353'
S3_ROW_SHA256 = 'e2b290abf2b8121e04ad3dab01ae15f69ec829733ef6ab65b8a537d2a8754145'
DYNAMIC_GRAMMAR_SHA256 = 'f903490eba8873125591398e5fe30e321e22f8cc4ec254055889c6fccd3d6cbf'


def _canonical_digest(rows: list[dict], fields: tuple[str, ...]) -> str:
    payload = [tuple(row[name] for name in fields) for row in rows]
    payload.sort(key=lambda value: json.dumps(value, ensure_ascii=False, separators=(',', ':')))
    encoded = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def _emit(nodes) -> str:
    """Produce a shortest witness for the deliberately small accepted regex grammar."""
    result = []
    for op, arg in nodes:
        name = str(op)
        if name == 'LITERAL':
            result.append(chr(arg))
        elif name == 'IN':
            if (len(arg) != 1 or str(arg[0][0]) != 'CATEGORY'
                    or arg[0][1] != _constants.CATEGORY_DIGIT):
                raise AssertionError(f'unsupported compatibility character class: {arg!r}')
            result.append('0')
        elif name == 'SUBPATTERN':
            if len(arg) != 4 or arg[1] not in (None, 0) or arg[2] not in (None, 0):
                raise AssertionError(f'unsupported compatibility group flags: {arg!r}')
            result.append(_emit(arg[-1]))
        elif name == 'BRANCH':
            result.append(_emit(arg[1][0]))
        elif name in ('MAX_REPEAT', 'MIN_REPEAT', 'POSSESSIVE_REPEAT'):
            minimum, _maximum, body = arg
            result.append(_emit(body) * minimum)
        elif name == 'AT':
            raise AssertionError(f'unsupported interior compatibility anchor: {arg!r}')
        else:
            raise AssertionError(f'unsupported compatibility regex operator: {name}')
    return ''.join(result)


def _compile_alias_union(pattern_features):
    """Compile anchored path regexes into one epsilon-NFA with feature labels.

    The accepted matrix language currently consists only of literals, Unicode
    decimal digits, branches, groups, and finite/optional/unbounded repeats.
    Any new regex construct fails closed until this proof is reviewed.
    Python's `$` also matches immediately before one final newline; that case
    is represented explicitly in each NFA.
    """
    edges: list[list[tuple[tuple[str, int | None], int]]] = []
    epsilon: list[list[int]] = []
    accepts: dict[int, set[str]] = defaultdict(set)

    def new_state() -> int:
        edges.append([])
        epsilon.append([])
        return len(edges) - 1

    def add_epsilon(source: int, target: int) -> None:
        epsilon[source].append(target)

    def add_edge(source: int, predicate: tuple[str, int | None], target: int) -> None:
        edges[source].append((predicate, target))

    def compile_sequence(nodes, start: int, finish: int) -> None:
        if not nodes:
            add_epsilon(start, finish)
            return
        current = start
        for index, (op, arg) in enumerate(nodes):
            name = str(op)
            following = finish if index == len(nodes) - 1 else new_state()
            if name == 'LITERAL':
                add_edge(current, ('literal', arg), following)
            elif name == 'IN':
                if (len(arg) != 1 or str(arg[0][0]) != 'CATEGORY'
                        or arg[0][1] != _constants.CATEGORY_DIGIT):
                    raise AssertionError(f'unsupported compatibility character class: {arg!r}')
                add_edge(current, ('digit', None), following)
            elif name == 'SUBPATTERN':
                if len(arg) != 4 or arg[1] not in (None, 0) or arg[2] not in (None, 0):
                    raise AssertionError(f'unsupported compatibility group flags: {arg!r}')
                compile_sequence(arg[-1], current, following)
            elif name == 'BRANCH':
                for branch in arg[1]:
                    branch_start, branch_finish = new_state(), new_state()
                    add_epsilon(current, branch_start)
                    compile_sequence(branch, branch_start, branch_finish)
                    add_epsilon(branch_finish, following)
            elif name in ('MAX_REPEAT', 'MIN_REPEAT', 'POSSESSIVE_REPEAT'):
                minimum, maximum, body = arg
                position = current
                for _ in range(minimum):
                    body_finish = new_state()
                    compile_sequence(body, position, body_finish)
                    position = body_finish
                if maximum == _constants.MAXREPEAT:
                    add_epsilon(position, following)
                    body_finish = new_state()
                    compile_sequence(body, position, body_finish)
                    add_epsilon(body_finish, position)
                    add_epsilon(body_finish, following)
                else:
                    for _ in range(maximum - minimum):
                        add_epsilon(position, following)
                        body_finish = new_state()
                        compile_sequence(body, position, body_finish)
                        position = body_finish
                    add_epsilon(position, following)
            else:
                raise AssertionError(f'unsupported compatibility regex operator: {name}')
            current = following

    starts = []
    for pattern, features in pattern_features:
        if not pattern.startswith('^') or not pattern.endswith('$'):
            raise AssertionError(f'compatibility alias is not fully anchored: {pattern!r}')
        parsed = list(_parser.parse(pattern, 0))
        if (not parsed or str(parsed[0][0]) != 'AT'
                or str(parsed[0][1]) not in ('AT_BEGINNING', 'AT_BEGINNING_STRING')
                or str(parsed[-1][0]) != 'AT'
                or str(parsed[-1][1]) not in ('AT_END', 'AT_END_STRING')):
            raise AssertionError(f'unsupported compatibility anchors: {pattern!r}')
        start, body_finish, finish = new_state(), new_state(), new_state()
        starts.append(start)
        compile_sequence(parsed[1:-1], start, body_finish)
        add_epsilon(body_finish, finish)
        add_edge(body_finish, ('literal', ord('\n')), finish)
        accepts[finish].update(features)

    root = new_state()
    for start in starts:
        add_epsilon(root, start)
    return edges, epsilon, accepts, root


def _ambiguity_witness(pattern_features):
    """Return a witness accepted for distinct features, or prove none exists."""
    edges, epsilon, accepts, root = _compile_alias_union(pattern_features)

    @lru_cache(maxsize=None)
    def closure(seed: tuple[int, ...]) -> frozenset[int]:
        found = set(seed)
        stack = list(seed)
        while stack:
            state = stack.pop()
            for target in epsilon[state]:
                if target not in found:
                    found.add(target)
                    stack.append(target)
        return frozenset(found)

    initial = closure((root,))
    queue = deque([(initial, '')])
    visited = {initial}
    digit = next(chr(codepoint) for codepoint in range(0x660, 0x670)
                if category(chr(codepoint)) == 'Nd')

    while queue:
        active, prefix = queue.popleft()
        features = set()
        for state in active:
            features.update(accepts.get(state, ()))
        if len(features) > 1:
            return prefix, features

        literals = {chr(predicate[1])
                    for state in active
                    for predicate, _target in edges[state]
                    if predicate[0] == 'literal'}
        alphabet = set(literals)
        if (any(predicate[0] == 'digit'
                for state in active
                for predicate, _target in edges[state]) and digit not in alphabet):
            alphabet.add(digit)
        other = '\U0001f6a7'
        while other in alphabet or category(other) == 'Nd':
            other = chr(ord(other) + 1)
        alphabet.add(other)

        for character in sorted(alphabet):
            moved = set()
            for state in active:
                for predicate, target in edges[state]:
                    if (predicate[0] == 'literal' and character == chr(predicate[1])
                            or predicate[0] == 'digit' and category(character) == 'Nd'):
                        moved.add(target)
            if moved:
                target = closure(tuple(sorted(moved)))
                if target not in visited:
                    visited.add(target)
                    queue.append((target, prefix + character))
    return None


def test_static_alias_intersection_engine_detects_overlaps_and_dollar_newline():
    assert _ambiguity_witness((('^same$', {'left'}), ('^same$', {'right'}))) == ('same', {'left', 'right'})
    witness = _ambiguity_witness((('^path\\d+$', {'number'}), ('^path7$', {'literal'})))
    assert witness is not None and witness[0] == 'path7' and witness[1] == {'number', 'literal'}
    witness = _ambiguity_witness((('^edge$', {'plain'}), ('^edge\\n$', {'embedded-newline'})))
    assert witness is not None and witness[0] == 'edge\n' and witness[1] == {'plain', 'embedded-newline'}
    assert _ambiguity_witness((('^left$', {'left'}), ('^right$', {'right'}))) is None


def test_static_alias_catalog_and_s3_rows_are_exactly_pinned():
    from preprocessing.feature_compatibility import _feature_matrix

    matrix = _feature_matrix()
    aliases = matrix['path_aliases']
    rows = matrix['s3_contract_coverage']
    dynamic = matrix['dynamic_profile_grammar']
    assert dict(sorted(Counter(item['consumer'] for item in aliases).items())) == ALL_ALIAS_COUNTS
    assert len(aliases) == 4855
    assert _canonical_digest(aliases, ('consumer', 'pattern', 'feature')) == ALL_ALIAS_SHA256
    assert len(rows) == 528
    assert _canonical_digest(rows, ('consumer', 'path_pattern', 'feature')) == S3_ROW_SHA256
    assert len(dynamic) == 235
    assert _canonical_digest(dynamic, ('boundary', 'segments', 'feature')) == DYNAMIC_GRAMMAR_SHA256

    assert dict((consumer, sum(row['consumer'] == consumer for row in rows))
                for consumer in S3_CONSUMERS) == S3_ROW_COUNTS
    assert dict((consumer, sum(alias['consumer'] == consumer for alias in aliases))
                for consumer in S3_CONSUMERS) == S3_ALIAS_COUNTS

    for consumer in S3_CONSUMERS:
        row_counter = Counter((row['path_pattern'], row['feature'])
                              for row in rows if row['consumer'] == consumer)
        alias_counter = Counter((alias['pattern'], alias['feature'])
                                for alias in aliases if alias['consumer'] == consumer)
        assert not (row_counter - alias_counter), consumer
        extras = alias_counter - row_counter
        assert sum(extras.values()) == (2 if consumer == 'rule4_simulation'
                                        else 96 if consumer == 'greenhouse_request' else 0), consumer
        if consumer not in ('rule4_simulation', 'greenhouse_request'):
            assert row_counter == alias_counter, consumer


def test_all_static_alias_languages_are_unambiguous_and_s3_witnesses_resolve():
    from preprocessing.feature_compatibility import _consumer_feature, _feature_matrix

    matrix = _feature_matrix()
    grouped = defaultdict(set)
    exact = Counter()
    for alias in matrix['path_aliases']:
        key = (alias['consumer'], alias['pattern'])
        grouped[key].add(alias['feature'])
        exact[(alias['consumer'], alias['pattern'], alias['feature'])] += 1
    assert all(count == 1 for count in exact.values())
    assert all(len(features) == 1 for features in grouped.values())

    by_consumer = defaultdict(list)
    for (consumer, pattern), features in grouped.items():
        by_consumer[consumer].append((pattern, features))
    assert set(by_consumer) == set(ALL_ALIAS_COUNTS)
    for consumer, entries in by_consumer.items():
        assert _ambiguity_witness(entries) is None, consumer

    for alias in matrix['path_aliases']:
        if alias['consumer'] not in S3_CONSUMERS:
            continue
        witness = _emit(list(_parser.parse(alias['pattern'], 0))[1:-1])
        assert re.fullmatch(alias['pattern'], witness), alias['pattern']
        assert _consumer_feature(alias['consumer'], witness) == alias['feature'], (alias, witness)


def test_independent_r1_paths_cover_every_s3_contract_row_bidirectionally():
    """Cross-check all finite S3 rows against the independently transcribed R1 paths."""
    from preprocessing.feature_compatibility import _consumer_feature, _feature_matrix
    from test_f02_b3_2_s3_r1 import expected

    matrix = _feature_matrix()
    rows = matrix['s3_contract_coverage']
    aliases = matrix['path_aliases']
    expected_paths = list(expected())
    expected_counts = {
        'rule4_simulation': 71, 'greenhouse_request': 37, 'irrigation': 67,
        'water_source': 29, 'pump_create': 72, 'pump_transition': 50,
        'pump_policy': 10, 'ventilation': 140, 'vent_lifecycle': 64,
    }
    assert dict(sorted(Counter(consumer for consumer, *_ in expected_paths).items())) == expected_counts
    assert len(expected_paths) == 540

    covered_rows = set()
    for consumer, path, feature, category in expected_paths:
        row_hits = [(index, row) for index, row in enumerate(rows)
                    if row['consumer'] == consumer
                    and re.fullmatch(row['path_pattern'], path)]
        assert len(row_hits) == 1, (consumer, path, len(row_hits))
        row_index, row = row_hits[0]
        assert (row['feature'], row['category']) == (feature, category), (consumer, path)
        alias_hits = [alias for alias in aliases
                      if alias['consumer'] == consumer
                      and re.fullmatch(alias['pattern'], path)]
        assert len(alias_hits) == 1 and alias_hits[0]['feature'] == feature, (consumer, path)
        assert _consumer_feature(consumer, path) == feature, (consumer, path)
        covered_rows.add(row_index)

    # Reverse direction: every published static S3 contract row has at least
    # one independently transcribed supported path; the 12 shared-root rows
    # intentionally have two distinct witnesses (root and .value).
    assert covered_rows == set(range(len(rows)))
    row_witness_counts = Counter(
        index for index, row in enumerate(rows)
        for consumer, path, _feature, _category in expected_paths
        if row['consumer'] == consumer and re.fullmatch(row['path_pattern'], path))
    assert len(row_witness_counts) == len(rows)
    assert set(row_witness_counts.values()) == {1, 2}
    assert sum(count == 2 for count in row_witness_counts.values()) == 12


def test_rule2_dynamic_profile_leaves_have_no_structured_static_alias_conflict():
    from preprocessing import feature_compatibility as compatibility
    from test_f02_b3_2_s1_r4 import BASE

    leaves = []

    def walk(value, parts, argument_path, profile_path):
        if isinstance(value, dict):
            for key, child in value.items():
                walk(child, parts + (key,), compatibility._path_child(argument_path, key),
                     compatibility._path_child(profile_path, key))
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, parts + (index,), argument_path + f'[{index}]',
                     profile_path + f'[{index}]')
        else:
            leaves.append((parts, argument_path, profile_path))

    for crop, definition in BASE['crops'].items():
        walk(definition, ('crops', crop), compatibility._path_child('args[0].crops', crop),
             compatibility._path_child('profile_data.crops', crop))
    assert len(leaves) == 1736
    for parts, argument_path, profile_path in leaves:
        expected = compatibility._resolve_dynamic_profile(BASE, parts)
        assert expected['status'] == 'mapped', argument_path
        assert compatibility._consumer_feature(
            'rule2', argument_path, profile=BASE, segments=parts) == expected['feature'], argument_path
        assert compatibility._consumer_feature(
            'rule2', profile_path, profile=BASE, segments=parts) == expected['feature'], profile_path


def test_s3_dynamic_profile_roots_are_disjoint_from_static_child_aliases():
    from preprocessing.feature_compatibility import _feature_matrix

    aliases = _feature_matrix()['path_aliases']
    vent_profile_aliases = [item['pattern'] for item in aliases
                            if item['consumer'] == 'ventilation'
                            and 'profile_data' in item['pattern']]
    simulation_profile_aliases = [item['pattern'] for item in aliases
                                  if item['consumer'] == 'rule4_simulation'
                                  and 'simulation_profiles' in item['pattern']]
    assert vent_profile_aliases == ['^profile_data$']
    assert simulation_profile_aliases == ['^simulation_profiles$']
    assert all('profile_data' not in item['pattern'] for item in aliases
               if item['consumer'] == 'ventilation' and item['pattern'] != '^profile_data$')
    assert all('simulation_profiles' not in item['pattern'] for item in aliases
               if item['consumer'] == 'rule4_simulation'
               and item['pattern'] != '^simulation_profiles$')


def test_g02_audit_groups_fail_closed_on_missing_or_nonpassing_nodes(tmp_path):
    import runpy
    from pathlib import Path

    audit = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                               'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'))
    g01_groups = audit['G01_PROOF_GROUPS']
    g02_groups = audit['G02_PROOF_GROUPS']
    assert all(isinstance(nodes, tuple) and nodes and
               all(isinstance(node, str) for node in nodes)
               for groups in (g01_groups, g02_groups)
               for _suite, nodes in groups.values())
    groups = {**g01_groups, **g02_groups}
    xml = tmp_path / 'g01-g02-groups.xml'
    check = audit['r10_consumer_group_issues']

    def cases(excluded=None, tag=None):
        body = []
        for suite, nodes in groups.values():
            for node in nodes:
                if excluded == (suite, node):
                    continue
                marker = f'<{tag}/>' if tag and excluded is None else ''
                body.append(f'<testcase classname="{suite}" name="{node}">{marker}</testcase>')
        xml.write_text('<testsuite>' + ''.join(body) + '</testsuite>', encoding='utf-8')

    cases()
    assert not check(xml, groups, required=tuple(groups))
    malformed = dict(groups)
    first_group = next(iter(malformed))
    suite, _nodes = malformed[first_group]
    malformed[first_group] = (suite, suite)
    assert check(xml, malformed, required=tuple(malformed))
    first_suite, first_nodes = next(iter(groups.values()))
    cases(excluded=(first_suite, first_nodes[0]))
    assert check(xml, groups, required=tuple(groups))
    cases(tag='skipped')
    assert check(xml, groups, required=tuple(groups))
    cases(tag='failure')
    assert check(xml, groups, required=tuple(groups))
    cases()
    assert check(xml, groups, required=tuple(groups) + ('removed_global_group',))
    assert not audit['completion_status']([], 0, (
        'independent_all_nine_consumers_bidirectional_semantics_and_carriers',))
    assert not audit['completion_status']([], 0, (
        'independent_all_supported_paths_and_ambiguities',))


def _load_global_gate_inputs(audit):
    from pathlib import Path

    manifest_path = audit['G01_G02_CONDITION_MANIFEST']
    inventory_path = audit['G01_G02_SOURCE_INVENTORY']
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    inventory = json.loads(inventory_path.read_text(encoding='utf-8'))
    return manifest, inventory


def _synthetic_complete_global_gate_inputs(audit):
    """Construct in-memory accepted fixtures to exercise the gate's PASS branch only."""
    manifest, inventory = _load_global_gate_inputs(audit)
    manifest['scope'] = 'REVIEWED_COMPLETE_GLOBAL_CONDITION_MAP'
    manifest['review_status'] = 'INDEPENDENTLY_REVIEWED'
    manifest['global_closure_authorized'] = True
    for obligation in manifest['global_obligations']:
        obligation['status'] = 'PROVEN'
    for condition in manifest['conditions']:
        condition['coverage_class'] = 'INDEPENDENTLY_COMPLETE'

    inventory['inventory_status'] = 'COMPLETE_INDEPENDENT_SOURCE_INVENTORY'
    inventory['independent_derivation_complete'] = True
    inventory['independent_review_status'] = 'APPROVED'
    inventory['global_closure_authorized'] = True
    inventory['coverage_dimensions'] = {
        key: 'COMPLETE' for key in audit['G01_G02_COVERAGE_DIMENSIONS']}
    inventory['known_unresolved_dimensions'] = []
    inventory['condition_coverage_status'] = 'COMPLETE'
    inventory['condition_coverage'] = [
        {'condition_id': condition['condition_id'],
         'source_symbols': list(condition['source_symbols']),
         'path_families': list(condition['path_families']),
         'invariants': list(condition['invariants']),
         'mandatory_proof_nodes': list(condition['required_proof_nodes']),
         'source_callsite_ids': [condition['condition_id'] + ':synthetic-callsite'],
         'independent_oracle_ids': list(condition['required_proof_nodes']),
         'bidirectional_path_coverage': True,
         'semantic_branch_coverage': True,
         'carrier_applicability_complete': True,
         'missing_error_conditional_complete': True,
         'evidence_identity_authority_complete': True,
         'ambiguity_status': 'COMPLETE',
         'condition_status': 'COMPLETE'}
        for condition in manifest['conditions']]
    all_source_files = list(inventory['source_files'])
    proof_nodes = sorted({node for condition in manifest['conditions']
                          for node in condition['required_proof_nodes']})
    for consumer in inventory['consumers']:
        consumer['complete'] = True
        consumer['source_callsite_inventory_status'] = 'COMPLETE'
        consumer['signature_parameter_bindings_status'] = 'COMPLETE'
        consumer['semantic_branch_coverage_status'] = 'COMPLETE'
        consumer['carrier_applicability_status'] = 'COMPLETE'
        consumer['independent_oracle_status'] = 'COMPLETE'
        consumer['source_call_sites'] = [f"{consumer['consumer']}:synthetic-source-callsite"]
        consumer['signature_parameter_bindings'] = [f"{consumer['consumer']}:synthetic-signature"]
        consumer['supported_path_families'] = list(consumer['known_path_families'])
        consumer['semantic_branches'] = ['positive', 'negative', 'missing', 'conditional']
        consumer['carrier_intersections'] = ['direct', 'nested', 'typed metadata']
        consumer['authority_restrictions'] = ['no actuation authority']
        consumer['independent_oracle_nodes'] = list(proof_nodes)
        consumer['source_files'] = all_source_files

    inventory['dynamic_grammars'] = [
        {'boundary': name, 'structural_status': 'COMPLETE',
         'static_intersection_status': 'COMPLETE',
         'unsupported_syntax_status': 'FAIL_CLOSED',
         'validator_symbols': [f'{name}.validator'],
         'key_domains': [f'{name}.validated-key-domain']}
        for name in ('rule2', 'ventilation', 'simulation')]
    inventory['ambiguity_analysis'] = {
        'static_languages_complete': True,
        'dynamic_static_intersections_complete': True,
        'consumer_path_ambiguities_complete': True,
        'unresolved_ambiguities': [],
    }
    return manifest, inventory


def _global_gate(audit, manifest, inventory, **overrides):
    import hashlib

    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + '\\n').encode('utf-8')
    inventory_bytes = (json.dumps(inventory, ensure_ascii=False, indent=2) + '\\n').encode('utf-8')
    arguments = {
        'condition_manifest': manifest,
        'condition_sha256': hashlib.sha256(manifest_bytes).hexdigest(),
        'source_inventory': inventory,
        'source_inventory_sha256': hashlib.sha256(inventory_bytes).hexdigest(),
        'test_exit': 0,
        'proof_issues': [],
        'g01_group_issues': [],
        'g02_group_issues': [],
        'isolation_issues': [],
        'generator_issues': [],
        'execution_issues': [],
        'expected_condition_sha256': hashlib.sha256(manifest_bytes).hexdigest(),
        'expected_source_inventory_sha256': hashlib.sha256(inventory_bytes).hexdigest(),
    }
    arguments.update(overrides)
    return audit['g01_g02_global_gate_issues'](**arguments)


def test_g01_g02_global_gate_is_conditional_and_accepts_complete_inputs():
    import runpy
    from pathlib import Path

    audit_path = Path(__file__).resolve().parents[1] / 'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'
    audit = runpy.run_path(str(audit_path))
    manifest, inventory = _synthetic_complete_global_gate_inputs(audit)
    assert not _global_gate(audit, manifest, inventory)

    bounded = audit['proven_obligations']([], 0, [])
    conditional_global = audit['G01_G02_GLOBAL_IDS']
    unresolved = audit['unresolved_obligations'](
        bounded + conditional_global, numerical_proven=True, package_a_proven=True)
    assert not set(conditional_global).intersection(unresolved)
    assert audit['completion_status']([], 0, unresolved)


def test_g01_g02_global_gate_rejects_identity_and_source_inventory_mutations():
    import runpy
    from pathlib import Path

    audit_path = Path(__file__).resolve().parents[1] / 'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'
    audit = runpy.run_path(str(audit_path))
    manifest, inventory = _synthetic_complete_global_gate_inputs(audit)
    assert not _global_gate(audit, manifest, inventory)

    altered = json.loads(json.dumps(manifest))
    altered['conditions'][0]['condition_id'] = 'G01-99'
    issues = audit['g01_g02_condition_manifest_issues'](altered)
    assert any('condition IDs are missing' in issue for issue in issues)

    altered = json.loads(json.dumps(manifest))
    altered['conditions'][0]['required_proof_nodes'][0] = 'substituted::proof_node'
    issues = audit['g01_g02_condition_manifest_issues'](altered)
    assert any('exact required proof-node identity mismatch' in issue for issue in issues)

    altered = json.loads(json.dumps(manifest))
    altered['global_obligations'].append({'id': 'substituted-global', 'condition_ids': [], 'status': 'PROVEN'})
    issues = audit['g01_g02_condition_manifest_issues'](altered)
    assert any('missing or non-object values' in issue or
               'missing, extra, duplicated, or reordered' in issue for issue in issues)

    altered_inventory = json.loads(json.dumps(inventory))
    altered_inventory['consumers'].append(None)
    issues = audit['g01_g02_source_inventory_issues'](altered_inventory)
    assert any('missing, extra, duplicated, or reordered' in issue for issue in issues)

    altered_inventory = json.loads(json.dumps(inventory))
    altered_inventory['source_files']['services/rule4_simulation.py'] = '0' * 64
    issues = audit['g01_g02_source_inventory_issues'](altered_inventory)
    assert any('source identity digest mismatch' in issue for issue in issues)

    altered_inventory = json.loads(json.dumps(inventory))
    altered_inventory['dynamic_grammars'][1] = None
    issues = audit['g01_g02_source_inventory_issues'](altered_inventory)
    assert any('non-object' in issue for issue in issues)

    altered_inventory = json.loads(json.dumps(inventory))
    altered_inventory['condition_coverage'].pop()
    issues = audit['g01_g02_condition_source_binding_issues'](manifest, altered_inventory)
    assert any('missing, extra, duplicated, or reordered' in issue for issue in issues)
    altered_inventory = json.loads(json.dumps(inventory))
    altered_inventory['condition_coverage'][0]['path_families'] = ['substituted-path-family']
    issues = audit['g01_g02_condition_source_binding_issues'](manifest, altered_inventory)
    assert any('path_families identity differs' in issue for issue in issues)
    altered_inventory = json.loads(json.dumps(inventory))
    altered_inventory['condition_coverage'][0]['independent_oracle_ids'] = ['substituted::oracle']
    issues = audit['g01_g02_condition_source_binding_issues'](manifest, altered_inventory)
    assert any('independent oracle node identities differ' in issue for issue in issues)

    issues = _global_gate(audit, manifest, inventory,
                          expected_condition_sha256='0' * 64,
                          expected_source_inventory_sha256='f' * 64)
    assert any('condition manifest digest differs' in issue for issue in issues)
    assert any('source inventory digest differs' in issue for issue in issues)

    current_manifest, current_inventory = _load_global_gate_inputs(audit)
    current_issues = _global_gate(audit, current_manifest, current_inventory)
    assert any('independent source inventory is incomplete' in issue for issue in current_issues)
    assert any('global coverage is not COMPLETE' in issue for issue in current_issues)
    bounded = audit['proven_obligations']([], 0, [])
    conditional_global = () if current_issues else audit['G01_G02_GLOBAL_IDS']
    unresolved = audit['unresolved_obligations'](
        bounded + conditional_global, numerical_proven=True, package_a_proven=True)
    assert set(audit['G01_G02_GLOBAL_IDS']).issubset(unresolved)
    assert not audit['completion_status']([], 0, unresolved)


def test_g01_g02_global_gate_requires_child_and_generator_prerequisites(tmp_path, monkeypatch):
    import runpy
    from pathlib import Path

    audit_path = Path(__file__).resolve().parents[1] / 'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'
    audit = runpy.run_path(str(audit_path))
    manifest, inventory = _synthetic_complete_global_gate_inputs(audit)
    failures = (
        {'test_exit': 1},
        {'proof_issues': ['required node skipped']},
        {'g01_group_issues': ['missing G01 node']},
        {'g02_group_issues': ['missing G02 node']},
        {'isolation_issues': ['database path outside root']},
        {'generator_issues': ['canonical --check failed']},
        {'execution_issues': ['candidate is not a clean committed tree']},
        {'execution_issues': ['audit process Python version is not the authorized CPython 3.12.12']},
    )
    for failure in failures:
        issues = _global_gate(audit, manifest, inventory, **failure)
        assert issues, failure
        bounded = audit['proven_obligations']([], 0, [])
        unresolved = audit['unresolved_obligations'](
            bounded, numerical_proven=True, package_a_proven=True)
        assert set(audit['G01_G02_GLOBAL_IDS']).issubset(unresolved)
        assert not audit['completion_status']([], 0, unresolved)

    source = tmp_path / 'source.xml'
    source.write_text('<testsuite/>', encoding='utf-8')
    destination = tmp_path / 'retained.xml'
    destination.write_text('prior-evidence', encoding='utf-8')
    issues = audit['persist_audit_artifacts'](
        {'junit': source}, {'junit': destination})
    assert any('FileExistsError' in issue for issue in issues)
    assert destination.read_text(encoding='utf-8') == 'prior-evidence'

    fresh_destination = tmp_path / 'new.xml'
    issues = audit['persist_audit_artifacts'](
        {'junit': source}, {'junit': fresh_destination})
    assert not issues
    assert fresh_destination.read_text(encoding='utf-8') == '<testsuite/>'
    assert fresh_destination.stat().st_mode & 0o077 == 0

    import os
    import tempfile
    monkeypatch.delenv('AGRISENSE_DB_PATH', raising=False)
    monkeypatch.delenv('AGRISENCE_DB_PATH', raising=False)
    with tempfile.TemporaryDirectory(prefix=audit['AUDIT_TMPDIR_PREFIX'], dir='/tmp') as raw_tmp:
        private_tmp = Path(raw_tmp)
        os.chmod(private_tmp, 0o700)
        monkeypatch.setenv('TMPDIR', str(private_tmp))
        assert not audit['strict_safety_preflight']()
        active = private_tmp / 'agrisence-r6-audit-test'
        active.mkdir(mode=0o700)
        assert not audit['strict_safety_preflight'](allow_active_audit_temp=True)
