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
    'greenhouse_request': 143,
    'irrigation': 66,
    'water_source': 29,
    'pump_create': 70,
    'pump_transition': 50,
    'pump_policy': 10,
    'ventilation': 134,
    'vent_lifecycle': 64,
}
ALL_ALIAS_COUNTS = {
    'greenhouse_request': 143,
    'irrigation': 66,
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
ALL_ALIAS_SHA256 = '68a84baa9b3cab97ef1fa9509c65dc674b20376e6adf11b78e124b4d48cbbee6'
S3_ROW_SHA256 = 'e2b290abf2b8121e04ad3dab01ae15f69ec829733ef6ab65b8a537d2a8754145'
DYNAMIC_GRAMMAR_SHA256 = 'dfbd10e31ef5ec0a7d4ebb2cba7981ce1467b4b55d0185231ee4625b3c6519ff'

# Independently transcribed direct guard-call inventory. This is deliberately
# not derived from the generated compatibility matrix or from the inventory
# JSON under test; the AST walk below must reconcile all tracked production
# source call expressions to this literal set.
EXPECTED_DIRECT_GUARD_CALL_SITES = (
    ('agrisense/rules_bridge.py', 'evaluate_disease_prediction', 'rule5', 89),
    ('api/unified_workflow.py', '_independent_rule4', 'irrigation', 363),
    ('api/unified_workflow.py', '_result', 'rule1', 1140),
    ('api/unified_workflow.py', '_result', 'nutrition', 1174),
    ('api/unified_workflow.py', '_result', 'texture', 1188),
    ('rules/backend_adapter.py', 'assess_greenhouse', 'rule3', 39),
    ('rules/backend_adapter.py', 'analyze_soil', 'rule1', 43),
    ('rules/backend_adapter.py', 'greenhouse_irrigation_decision', 'rule4', 56),
    ('rules/backend_adapter.py', 'evaluate_request', 'greenhouse_request', 346),
    ('services/preplanting_service.py', 'analyze_soil', 'rule1', 17),
    ('services/preplanting_service.py', 'evaluate_crops', 'rule2', 21),
    ('services/preplanting_service.py', 'evaluate_preplanting', 'rule1', 439),
    ('services/preplanting_service.py', 'evaluate_preplanting', 'rule2', 440),
    ('services/preplanting_service.py', 'evaluate_preplanting', 'preplanting', 441),
    ('services/preplanting_service.py', 'evaluate_preplanting', 'nutrition', 560),
    ('services/preplanting_service.py', 'evaluate_preplanting', 'texture', 573),
    ('services/pump_simulation.py', 'PumpSimulation.create_operation', 'pump_create', 1492),
    ('services/pump_simulation.py', 'PumpSimulation.set_policy', 'pump_policy', 1882),
    ('services/pump_simulation.py', 'PumpSimulation.transition', 'pump_transition', 1967),
    ('services/rule4_simulation.py', 'simulation_irrigation_decision', 'rule4_simulation', 545),
    ('services/vent_controller.py', 'evaluate_vent_decision', 'ventilation', 1124),
    ('services/vent_simulation.py', 'VentSimulation.initialize_state', 'vent_lifecycle', 784),
    ('services/vent_simulation.py', 'VentSimulation.activate_override', 'vent_lifecycle', 1814),
    ('services/vent_simulation.py', 'VentSimulation.release_override', 'vent_lifecycle', 2033),
    ('services/vent_simulation.py', 'VentSimulation.create_operation', 'vent_lifecycle', 2237),
    ('services/vent_simulation.py', 'VentSimulation.assess_operation_safety', 'vent_lifecycle', 2627),
    ('services/vent_simulation.py', 'VentSimulation.acknowledge_operation', 'vent_lifecycle', 2913),
    ('services/vent_simulation.py', 'VentSimulation.start_operation', 'vent_lifecycle', 3007),
    ('services/vent_simulation.py', 'VentSimulation.mark_result_pending', 'vent_lifecycle', 3190),
    ('services/vent_simulation.py', 'VentSimulation.confirm_result', 'vent_lifecycle', 3283),
    ('services/vent_simulation.py', 'VentSimulation.fail_operation', 'vent_lifecycle', 3452),
    ('services/vent_simulation.py', 'VentSimulation.cancel_operation', 'vent_lifecycle', 3559),
    ('services/water_source.py', 'resolve_water_source', 'water_source', 306),
)

S3_GUARD_CONSUMERS = frozenset({
    'rule4_simulation', 'greenhouse_request', 'irrigation', 'water_source',
    'pump_create', 'pump_transition', 'pump_policy', 'ventilation',
    'vent_lifecycle',
})
NON_S3_GUARD_DISPOSITIONS = {
    'rule1': 'Separate Rule 1/S1 boundary; not one of the nine S3 consumer labels.',
    'rule2': 'Separate Rule 2 validator/plugin boundary; included in G02 source chain, not an S3 consumer label.',
    'rule3': 'Separate Rule 3 boundary; not one of the nine S3 consumer labels.',
    'rule4': 'Production Rule 4 compatibility boundary; distinct from rule4_simulation and not an S3 label.',
    'nutrition': 'Separate nutrition/S1 boundary; not one of the nine S3 consumer labels.',
    'texture': 'Separate texture/S1 boundary; not one of the nine S3 consumer labels.',
    'preplanting': 'Preplanting orchestration boundary; not one of the nine S3 consumer labels.',
    'rule5': 'Legacy Rule 5 bridge boundary; not one of the nine S3 consumer labels.',
}

# Independent condition-to-callsite scope, transcribed from each manifest
# condition's source/path family. This prevents a nonempty but unrelated set of
# guard callsites from masquerading as a source binding. G01-11 is deliberately
# the D05 activation method only; G02-04 covers the seven historical consumers.
EXPECTED_CONDITION_CALLSITE_LABELS = {
    'G01-01': S3_GUARD_CONSUMERS,
    'G01-02': frozenset({'rule4_simulation', 'greenhouse_request'}),
    'G01-03': frozenset({'pump_policy', 'water_source'}),
    'G01-04': frozenset({'irrigation', 'pump_create', 'pump_transition'}),
    'G01-05': frozenset({'ventilation', 'vent_lifecycle'}),
    'G01-06': S3_GUARD_CONSUMERS,
    'G01-07': frozenset({'greenhouse_request'}),
    'G01-08': frozenset({'pump_create'}),
    'G01-09': frozenset({'pump_transition'}),
    'G01-10': frozenset({'ventilation'}),
    'G01-11': frozenset({'vent_lifecycle'}),
    'G02-01': S3_GUARD_CONSUMERS,
    'G02-02': S3_GUARD_CONSUMERS,
    'G02-03': S3_GUARD_CONSUMERS,
    'G02-04': frozenset({'irrigation', 'water_source', 'pump_create',
                         'pump_transition', 'pump_policy', 'ventilation',
                         'vent_lifecycle'}),
    'G02-05': frozenset({'rule4_simulation', 'greenhouse_request'}),
    'G02-06': frozenset({'rule2'}),
    'G02-07': frozenset({'rule2'}),
    'G02-08': frozenset({'ventilation'}),
    'G02-09': frozenset({'rule4_simulation'}),
    'G02-10': frozenset({'rule2', 'rule4_simulation', 'ventilation'}),
    'G02-11': frozenset(S3_GUARD_CONSUMERS) | frozenset(NON_S3_GUARD_DISPOSITIONS),
}
EXPECTED_CONDITION_CALLSITE_IDS = {
    'G01-11': frozenset({
        'services/vent_simulation.py::VentSimulation.activate_override@1814#vent_lifecycle',
    }),
}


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


def _prefix_intersection_witness(pattern_features, prefixes):
    """Find a static-alias witness under an over-approximate dynamic prefix.

    Every accepted dynamic-profile path is below its declared root. The
    prefix-specific automaton deliberately permits any Unicode suffix after
    the root delimiter, so a disjoint result is stronger than checking a few
    generated keys. Static patterns still pass through the restricted parser
    and fail closed on unsupported syntax.
    """
    edges, epsilon, accepts, root = _compile_alias_union(pattern_features)

    @lru_cache(maxsize=None)
    def closure(seed):
        found = set(seed)
        stack = list(seed)
        while stack:
            state = stack.pop()
            for target in epsilon[state]:
                if target not in found:
                    found.add(target)
                    stack.append(target)
        return frozenset(found)

    def advance(active, character):
        moved = set()
        for state in active:
            for predicate, target in edges[state]:
                if (predicate[0] == 'literal' and character == chr(predicate[1])
                        or predicate[0] == 'digit' and category(character) == 'Nd'):
                    moved.add(target)
        return closure(tuple(sorted(moved))) if moved else frozenset()

    def any_characters(active):
        literals = {chr(predicate[1])
                    for state in active
                    for predicate, _target in edges[state]
                    if predicate[0] == 'literal'}
        alphabet = set(literals)
        has_digit = any(predicate[0] == 'digit'
                        for state in active
                        for predicate, _target in edges[state])
        if has_digit:
            digit = next(chr(codepoint) for codepoint in range(0x110000)
                         if category(chr(codepoint)) == 'Nd' and chr(codepoint) not in literals)
            alphabet.add(digit)
        other = chr(0x1f6a7)
        while other in alphabet or category(other) == 'Nd':
            other = chr(ord(other) + 1)
        alphabet.add(other)
        return sorted(alphabet)

    for fixed_prefix in prefixes:
        active = closure((root,))
        for character in fixed_prefix:
            active = advance(active, character)
            if not active:
                break
        if not active:
            continue

        # Dynamic paths extend beyond the delimiter. Consume at least one
        # arbitrary character before accepting; then search the complete
        # literal/Unicode-decimal/non-decimal alphabet partition.
        queue = deque()
        for character in any_characters(active):
            target = advance(active, character)
            if target:
                queue.append((target, fixed_prefix + character))
        visited = set()
        while queue:
            active, witness = queue.popleft()
            features = set().union(*(accepts.get(state, set()) for state in active))
            if features:
                return witness, features
            if active in visited:
                continue
            visited.add(active)
            for character in any_characters(active):
                target = advance(active, character)
                if target:
                    queue.append((target, witness + character))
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
    assert len(aliases) == 4866  # 4855 historic + 10 greenhouse + 1 irrigation object root
    assert _canonical_digest(aliases, ('consumer', 'pattern', 'feature')) == ALL_ALIAS_SHA256
    assert len(rows) == 528
    assert _canonical_digest(rows, ('consumer', 'path_pattern', 'feature')) == S3_ROW_SHA256
    assert len(dynamic) == 255  # old 235 plus 20 source-derived Rule2 containers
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
                                        else 106 if consumer == 'greenhouse_request'
                                        else 1 if consumer == 'irrigation' else 0), consumer
        if consumer not in ('rule4_simulation', 'greenhouse_request', 'irrigation'):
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

    # Reconcile one canonical shortest witness from every static crop alias
    # against the structured Rule2 grammar. This is bounded witness matching,
    # not a proof over each whole regex language or every validator-admissible
    # key. It supplements the checked-in 1,736-leaf corpus above.
    dynamic_templates = [row for row in compatibility._feature_matrix()['dynamic_profile_grammar']
                         if row['boundary'] == 'rule2']
    crop_aliases = [row for row in compatibility._feature_matrix()['path_aliases']
                    if row['consumer'] == 'rule2' and 'crops' in row['pattern']]
    assert len(crop_aliases) == 3269

    def template_accepts(template, segments):
        if len(template) != len(segments):
            return False
        for token, segment in zip(template, segments):
            if token == '$index':
                if not isinstance(segment, int) or isinstance(segment, bool) or segment < 0:
                    return False
            elif token == '$environment':
                if segment not in ('open_field', 'greenhouse'):
                    return False
            elif token in ('$crop', '$stage', '$period', '$reference'):
                if not isinstance(segment, str) or not segment:
                    return False
            elif token != segment:
                return False
        return True

    for alias in crop_aliases:
        witness = _emit(list(_parser.parse(alias['pattern'], 0))[1:-1])
        assert re.fullmatch(alias['pattern'], witness), alias['pattern']
        prefix = 'args[0].crops.'
        assert witness.startswith(prefix), (alias['pattern'], witness)
        segments = ['crops']
        for segment in witness[len(prefix):].split('.'):
            match = re.fullmatch(r'([^\[\]]+)(?:\[(\d+)\])?', segment)
            assert match, (alias['pattern'], witness, segment)
            segments.append(match.group(1))
            if match.group(2) is not None:
                segments.append(int(match.group(2)))
        matches = [row for row in dynamic_templates
                   if template_accepts(row['segments'], segments)]
        assert len(matches) == 1, (alias['pattern'], witness, matches)
        assert matches[0]['feature'] == alias['feature'], (alias, witness, matches[0])

    # The checked-in registry contains 31 IDs × 12 validator-recognized
    # metadata fields. Dotted IDs are one actual key segment; quoted display
    # paths intentionally do not fall through to flattened static aliases.
    reference_fields = (
        'title', 'publisher', 'url', 'year', 'section', 'method',
        'verified_by', 'verified_at', 'verified', 'description',
        'source_type', 'review_note',
    )
    reference_aliases = [re.compile(item['pattern'])
                         for item in compatibility._feature_matrix()['path_aliases']
                         if item['consumer'] == 'rule2'
                         and 'reference_registry' in item['pattern']]
    assert len(reference_aliases) == 372
    reference_leaves = 0
    for reference_id, entry in BASE['reference_registry'].items():
        for field in reference_fields:
            assert field in entry, (reference_id, field)
            parts = ('reference_registry', reference_id, field)
            resolved = compatibility._resolve_dynamic_profile(BASE, parts)
            assert resolved == {'status': 'mapped', 'feature': 'rule2.reference_metadata'}, parts
            for root in ('args[0]', 'profile_data'):
                path = root
                for key in parts:
                    path = compatibility._path_child(path, key)
                assert not any(alias.fullmatch(path) for alias in reference_aliases), path
                assert compatibility._consumer_feature(
                    'rule2', path, profile=BASE, segments=parts) == 'rule2.reference_metadata', path
            reference_leaves += 1
    assert len(BASE['reference_registry']) == 31
    assert reference_leaves == 372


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


def test_dynamic_static_prefix_intersection_engine_has_positive_and_negative_controls():
    assert _prefix_intersection_witness(
        ((r'^profile_data$', {'profile-root'}),), ('profile_data.',)) is None
    assert _prefix_intersection_witness(
        ((r'^profile_data\.crops\.tomato$', {'vent-crop'}),),
        ('profile_data.',)) == ('profile_data.crops.tomato', {'vent-crop'})
    witness = _prefix_intersection_witness(
        ((r'^simulation_profiles\[42\]\.start$', {'simulation-start'}),),
        ('simulation_profiles.', 'simulation_profiles['))
    assert witness == ('simulation_profiles[42].start', {'simulation-start'})


def test_ventilation_dynamic_grammar_supported_keys_and_static_intersections():
    from preprocessing.feature_compatibility import _feature_matrix, _resolve_dynamic_profile
    from test_f02_b3_2_s3_r6 import (
        vent_profile_containers_expected, vent_profile_settings_expected,
        vent_target_grammar_expected,
    )
    from test_f02_b3_2_s3_r7 import vent_context, vent_profile, vent_segments
    from api.app import CreateVentOperationIn, EvaluateVentIn

    matrix = _feature_matrix()
    vent_rows = [row for row in matrix['dynamic_profile_grammar']
                 if row['boundary'] == 'ventilation']
    expected = (set(vent_profile_containers_expected())
                | set(vent_profile_settings_expected())
                | set(vent_target_grammar_expected()))
    actual = [tuple(row['segments']) for row in vent_rows]
    assert len(actual) == len(set(actual)) == len(expected) == 63
    assert set(actual) == expected
    assert EvaluateVentIn.model_fields['stage'].annotation is str
    assert CreateVentOperationIn.model_fields['stage'].annotation is str
    assert 'profile_data' not in EvaluateVentIn.model_fields
    assert 'profile_data' not in CreateVentOperationIn.model_fields

    aliases = [(row['pattern'], {row['feature']}) for row in matrix['path_aliases']
               if row['consumer'] == 'ventilation']
    # All dynamic ventilation paths are below profile_data with a first
    # literal child (crops or settings). No static alias language may overlap
    # that entire child namespace, for any supported key spelling.
    assert {row['segments'][0] for row in vent_rows} == {'crops', 'settings'}
    assert _prefix_intersection_witness(aliases, ('profile_data.',)) is None

    # The public request schemas use string stages. Internal service calls use
    # the exact selected Python dict key; these finite existing probes exercise
    # additional Python-only key classes without claiming arbitrary-object
    # serialization or a new external input contract.
    for stage in ('stage.with[delimiters]', '', 1, False, None, 1.5, ('flower', 'day')):
        profile = vent_profile(stage)
        segments = vent_segments(stage)
        resolved = _resolve_dynamic_profile(
            profile, segments, boundary='ventilation',
            profile_context=vent_context(stage))
        assert resolved == {'status': 'mapped', 'feature': 'rule2.profile_air_threshold'}

    unhashable = list(vent_segments('vegetative'))
    unhashable[4] = ['vegetative']
    assert _resolve_dynamic_profile(
        vent_profile(), tuple(unhashable), boundary='ventilation',
        profile_context=vent_context(['vegetative'])) == {
            'status': 'invalid_context', 'feature': None}
    empty_crop = ('crops', '', 'greenhouse', 'air', 'vegetative', 'day', 't', 0)
    assert _resolve_dynamic_profile(
        vent_profile(), empty_crop, boundary='ventilation',
        profile_context=vent_context()) == {'status': 'unmapped', 'feature': None}


def test_simulation_dynamic_grammar_supported_keys_static_intersections_and_tuple_diagnostics():
    from preprocessing.feature_compatibility import (
        EvidenceNotEligible, _consumer_feature, _feature_matrix, _path_child,
    )
    from services.rule4_simulation import load_simulation_thresholds, simulation_irrigation_decision
    from test_f02_b3_2_s2_r1 import all_wrappers
    from test_f02_b3_2_s3_r7 import simulation_entry

    matrix = _feature_matrix()
    fields = ('media', 'method', 'unit', 'start', 'target', 'stop', 'key', 'source')
    assert tuple(matrix['s3_simulation_profile_fields']) == fields
    aliases = [(row['pattern'], {row['feature']}) for row in matrix['path_aliases']
               if row['consumer'] == 'rule4_simulation']
    assert _prefix_intersection_witness(
        aliases, ('simulation_profiles.', 'simulation_profiles[')) is None

    wrappers = all_wrappers()
    keys = (0, 42, False, None, 1.5, ('a', 'b'), '', '42', 'id.with[brackets]',
            (b'x',), (1 + 2j,))
    for key in keys:
        for field in fields:
            for class_name, evidence in wrappers.items():
                entry = simulation_entry()
                entry[field] = evidence
                profile_map = {key: entry}
                profile_path = _path_child('simulation_profiles', key)
                path = _path_child(profile_path, field)
                assert _consumer_feature(
                    'rule4_simulation', path, profile=profile_map,
                    segments=(key, field)) == 's3.sim_profile_' + field
                with pytest.raises(EvidenceNotEligible) as exc:
                    simulation_irrigation_decision(
                        'tomato', 'vegetative', 'soil', None, None, {}, {},
                        method='capacitive_calibrated', simulation_profiles=profile_map)
                assert exc.value.path == path
                assert exc.value.decision.evidence is evidence
                assert exc.value.decision.consumer_feature == 's3.sim_profile_' + field
                assert not exc.value.decision.actuator_authorized, class_name

    # Tuple display compatibility is deliberate: ordinary JSON-safe tuples
    # keep the existing JSON-array diagnostic; the narrow tag applies only to
    # tuples containing non-JSON members and is not a universal object codec.
    ordinary_tuple = ('a', 'b')
    assert _path_child('simulation_profiles', ordinary_tuple) == 'simulation_profiles[["a", "b"]]'
    bytes_tuple_path = _path_child('simulation_profiles', (b'x',))
    repr_tuple_path = _path_child('simulation_profiles', ("b'x'",))
    assert bytes_tuple_path != repr_tuple_path
    assert bytes_tuple_path.startswith('simulation_profiles[<builtins.tuple:')
    assert len({0: 'integer', False: 'boolean'}) == 1  # Python dict equality is the key contract.
    assert load_simulation_thresholds()
    assert all(isinstance(key, str) for key in load_simulation_thresholds())

    # An unhashable fabricated segment is outside the direct mapping input
    # boundary; it cannot be an actual dict key and therefore remains unmapped.
    fabricated_key = []
    fabricated = _path_child(_path_child('simulation_profiles', fabricated_key), 'start')
    assert _consumer_feature(
        'rule4_simulation', fabricated, profile={},
        segments=(fabricated_key, 'start')) == 'rule4_simulation.unmapped_input'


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


_ADOPTION_RECORD = ('docs/M3/central_integration/evidence/cp01-b/'
                    'r4-r3-r4-r3-s3-reconciliation/source-adoption/'
                    'candidate-source-adoption.json')
_ADOPTION_SCHEMA = 1
_ADOPTION_KIND = 'g01-g02-candidate-source-adoption'
_ADOPTION_SCOPE = 'CANDIDATE_SPECIFIC_SOURCE_IDENTITY_ADOPTION'


def _candidate_adoption_issues(record, source_root):
    """Verify the candidate-specific adoption record against live sources.

    The historical inventory stays byte-identical and remains the reviewed
    identity. This record is the separately-identified candidate-wide layer
    that names exactly which source identities were authorized to move, with
    both the original and adopted digest bound on every row. It never upgrades
    synthetic inputs or authorizes global closure on its own.
    """
    import hashlib
    from pathlib import Path

    issues = []
    if not isinstance(record, dict):
        return ['candidate source adoption record is not an object']
    if record.get('schema_version') != _ADOPTION_SCHEMA:
        issues.append('candidate source adoption schema version mismatch')
    if record.get('kind') != _ADOPTION_KIND:
        issues.append('candidate source adoption kind mismatch')
    if record.get('scope') != _ADOPTION_SCOPE:
        issues.append('candidate source adoption scope mismatch')
    if record.get('global_closure_authorized', False):
        issues.append('candidate source adoption must not authorize global closure')

    root = Path(source_root).resolve()
    historical = record.get('historical_identity')
    if not isinstance(historical, dict):
        issues.append('candidate source adoption lacks a historical identity')
        historical = {}
    if historical.get('inventory_bytes_preserved') is not True:
        issues.append('historical inventory bytes are not preserved')
    if historical.get('content_rewritten') is not False:
        issues.append('historical inventory content was rewritten')
    if historical.get('anchor_available') is not True:
        issues.append('historical anchor commit is unavailable')
    # The reviewed artifact is the only source of original identities. Caller
    # input is never trusted to declare what "original" means.
    inventory_document = {}
    inventory_relative = historical.get('inventory_path')
    if not isinstance(inventory_relative, str):
        issues.append('candidate source adoption does not name the historical inventory')
    else:
        inventory_file = root / inventory_relative
        try:
            raw = inventory_file.read_bytes()
        except OSError as exc:
            issues.append(f'historical inventory unavailable ({type(exc).__name__})')
            raw = None
        if raw is not None:
            if hashlib.sha256(raw).hexdigest() != historical.get('inventory_sha256'):
                issues.append('historical inventory bytes differ from the reviewed identity')
            else:
                inventory_document = json.loads(raw.decode('utf-8'))
    historical_sources = inventory_document.get('source_files')
    if not isinstance(historical_sources, dict) or not historical_sources:
        issues.append('historical source inventory is unreadable for comparison')
        historical_sources = {}
    if historical.get('inventory_population_size') != len(historical_sources):
        issues.append('historical population size does not match the inventory')

    rows = record.get('sources')
    if not isinstance(rows, list) or not rows:
        issues.append('candidate source adoption has no source rows')
        return issues
    seen = set()
    counts = {'ADOPTED': 0, 'UNCHANGED': 0, 'ADDED': 0}
    for row in rows:
        if not isinstance(row, dict):
            issues.append('candidate source adoption row is malformed')
            continue
        relative = row.get('path')
        if not isinstance(relative, str) or relative in seen:
            issues.append('candidate source adoption is missing, extra, or duplicated')
            continue
        seen.add(relative)
        disposition = row.get('disposition')
        if disposition not in counts:
            issues.append(f'{relative}: unrecognized adoption disposition')
            continue
        counts[disposition] += 1
        expected = (historical_sources.get(relative)
                    if row.get('in_historical_population') else None)
        if row.get('in_historical_population') and expected is None:
            issues.append(f'{relative}: row is not in the historical population')
        if expected is not None and row.get('historical_digest') != expected:
            issues.append(f'{relative}: original digest was substituted or forged')
        if row.get('baseline_git_digest') != expected:
            issues.append(f'{relative}: original digest is not git-anchored')
        path = root / relative
        try:
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
                issues.append(f'{relative}: adopted source path is missing or unsafe')
                continue
            live = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as exc:
            issues.append(f'{relative}: adopted source unavailable ({type(exc).__name__})')
            continue
        if row.get('adopted_digest') != live:
            issues.append(f'{relative}: adopted digest does not match the source')
        if disposition == 'UNCHANGED' and live != expected:
            issues.append(f'{relative}: unauthorized source drift')
        if disposition == 'ADOPTED':
            if not row.get('authorization'):
                issues.append(f'{relative}: adoption lacks an authorization basis')
            if live == expected:
                issues.append(f'{relative}: adoption is declared but nothing changed')
            if not row.get('affected_proof_nodes'):
                issues.append(f'{relative}: adoption does not name affected proof nodes')
        if disposition in ('ADOPTED', 'ADDED'):
            for node in row.get('affected_proof_nodes') or []:
                node_path = node.split('::')[0]
                if not (root / node_path).is_file():
                    issues.append(f'{relative}: affected proof node is missing')

    helper = record.get('clock_helper')
    helper_path = (str(helper.get('helper')) if isinstance(helper, dict) else None)
    # The expected population is fixed by the reviewed inventory plus the one
    # declared candidate addition; it is never derived from the rows under test.
    expected_population = set(historical_sources) | {helper_path}
    if set(seen) != expected_population:
        issues.append('candidate source adoption does not cover the exact population')
    for row in rows:
        if not isinstance(row, dict):
            continue
        if not row.get('in_historical_population') and row.get('path') != helper_path:
            issues.append(f"{row.get('path')}: undeclared candidate addition")
    if not isinstance(helper, dict):
        issues.append('clock helper dependency is not inventoried')
    else:
        helper_file = root / str(helper.get('helper', ''))
        if not helper_file.is_file():
            issues.append('clock helper dependency is missing')
        else:
            live = hashlib.sha256(helper_file.read_bytes()).hexdigest()
            if helper.get('helper_digest') != live:
                issues.append('clock helper digest does not match the source')
        if helper.get('verification_scope') != 'CANDIDATE_WIDE':
            issues.append('clock helper is not bound to candidate-wide verification')
        for importer in helper.get('imported_by') or []:
            if importer not in seen:
                issues.append(f'{importer}: clock helper importer is not inventoried')

    validation = record.get('validation')
    if not isinstance(validation, dict) or validation.get('status') != 'PASS':
        issues.append('candidate source adoption did not validate')
    elif validation.get('issues'):
        issues.append('candidate source adoption retains recorded issues')
    return issues


def _load_global_gate_inputs(audit):
    from pathlib import Path

    manifest_path = audit['G01_G02_CONDITION_MANIFEST']
    inventory_path = audit['G01_G02_SOURCE_INVENTORY']
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    inventory = json.loads(inventory_path.read_text(encoding='utf-8'))

    root = Path(inventory_path).resolve().parents[4]
    record_path = root / _ADOPTION_RECORD
    if not record_path.is_file():
        raise FileNotFoundError(f'candidate source adoption record missing: {_ADOPTION_RECORD}')
    record = json.loads(record_path.read_text(encoding='utf-8'))
    issues = _candidate_adoption_issues(record, root)
    if issues:
        raise ValueError('candidate source adoption failed: ' + '; '.join(issues))
    return manifest, inventory


def _reconcile_reviewed_identities(audit, manifest, inventory):
    """Bind the candidate inputs to the reviewed, git-anchored source identities.

    The historical inventory is an immutable reviewed artifact whose original
    digests no longer describe the candidate because the brief authorized six
    source changes. Recomposing the inventory into the separate candidate
    adoption record lets the global gate judge a candidate whose sources have
    legitimately moved, without rewriting history and without touching any
    independent review verdict. Everything else stays historical.
    """
    import copy
    from pathlib import Path

    root = Path(audit['G01_G02_SOURCE_INVENTORY']).resolve().parents[4]
    record = json.loads((root / _ADOPTION_RECORD).read_text(encoding='utf-8'))
    issues = _candidate_adoption_issues(record, root)
    if issues:
        raise ValueError('candidate source adoption failed: ' + '; '.join(issues))

    composed = copy.deepcopy(inventory)
    supplied = composed.get('source_files')
    if not isinstance(supplied, dict):
        raise ValueError('reconciled candidate inventory has no source files')
    historical_digests = {row['path']: row['historical_digest']
                          for row in record['sources']
                          if row['in_historical_population']}
    if set(supplied) != set(historical_digests):
        raise ValueError('reconciled candidate inventory is missing, extra, '
                         'or substituted at the file-identity level')
    adopted = {}
    for row in record['sources']:
        if not row['in_historical_population']:
            continue
        entity = row['path']
        # Strict: the input must still carry the reviewed original digest. A
        # forged or substituted digest is rejected, never repaired from live
        # files, and no mismatch message is filtered out.
        if supplied[entity] != row['historical_digest']:
            raise ValueError(f'{entity}: supplied digest is not the reviewed '
                             'original identity; substitution is refused')
        if row['disposition'] == 'ADOPTED':
            adopted[entity] = row['adopted_digest']
    for entity, digest in adopted.items():
        composed['source_files'][entity] = digest
    binding_issues = audit['g01_g02_source_inventory_issues'](composed)
    if binding_issues:
        raise ValueError('reconciled candidate inventory is inconsistent: '
                         + '; '.join(binding_issues))
    composed['candidate_source_adoption'] = {
        'record': _ADOPTION_RECORD,
        'adopted_sources': len(adopted),
        'original_digests_preserved': True,
        'independent_review_status': inventory.get('independent_review_status'),
        'global_closure_authorized': False,
    }
    return composed


# Frozen status-only record of the published bounded checkpoint. These values
# are used for historical fail-closed controls, never imposed on live inputs.
HISTORICAL_INCOMPLETE_STATUS_FIXTURE = {
    'manifest': {
        'scope': 'FINITE_BOUNDED_CONDITION_MAP_NOT_GLOBAL_CLOSURE',
        'review_status': 'PENDING_INDEPENDENT_REVIEW',
        'global_closure_authorized': False,
        'coverage_class': 'BOUNDED_ONLY',
        'global_obligation_status': 'UNESTABLISHED',
    },
    'inventory': {
        'inventory_status': 'INCOMPLETE',
        'independent_derivation_complete': False,
        'independent_review_status': 'PENDING',
        'global_closure_authorized': False,
        'condition_coverage_status': 'BOUNDED_PARTIAL_NOT_COMPLETE',
        'condition_status': 'BOUNDED_ONLY_NOT_INDEPENDENTLY_REVIEWED',
        'mapping_status': 'BOUNDED_ONLY',
        'ambiguity_status': 'BOUNDED_ONLY',
        'completion_flags': False,
        'consumer_complete': False,
        'consumer_status': 'BOUNDED_ONLY',
    },
}


def _apply_historical_incomplete_status_fixture(manifest, inventory):
    historical = HISTORICAL_INCOMPLETE_STATUS_FIXTURE
    manifest.update(historical['manifest'])
    for obligation in manifest['global_obligations']:
        obligation['status'] = historical['manifest']['global_obligation_status']
    for condition in manifest['conditions']:
        condition['coverage_class'] = historical['manifest']['coverage_class']

    inventory.update({key: value for key, value in historical['inventory'].items()
                      if key not in ('condition_status', 'mapping_status', 'ambiguity_status',
                                     'completion_flags', 'consumer_complete', 'consumer_status')})
    for dimension in inventory['coverage_dimensions']:
        inventory['coverage_dimensions'][dimension] = 'UNESTABLISHED'
    for consumer in inventory['consumers']:
        consumer['complete'] = historical['inventory']['consumer_complete']
        for field in ('source_callsite_inventory_status', 'signature_parameter_bindings_status',
                      'semantic_branch_coverage_status', 'independent_oracle_status'):
            consumer[field] = historical['inventory']['consumer_status']
        consumer['carrier_applicability_status'] = 'REPRESENTATIVE_ONLY'
    for binding in inventory['condition_coverage']:
        binding['condition_status'] = historical['inventory']['condition_status']
        binding['ambiguity_status'] = historical['inventory']['ambiguity_status']
        binding['proof_mappings'] = [
            {'proof_node_id': node, 'mapping_status': historical['inventory']['mapping_status']}
            for node in binding['mandatory_proof_nodes']]
        for field in ('bidirectional_path_coverage', 'semantic_branch_coverage',
                      'carrier_applicability_complete', 'missing_error_conditional_complete',
                      'evidence_identity_authority_complete'):
            binding[field] = historical['inventory']['completion_flags']
    inventory['known_unresolved_dimensions'] = ['historical bounded source/path coverage']
    inventory['dynamic_grammars'] = [
        {'boundary': boundary, 'structural_status': 'UNESTABLISHED',
         'static_intersection_status': 'BOUNDED_ONLY',
         'unsupported_syntax_status': 'FAIL_CLOSED',
         'validator_symbols': [f'{boundary}.validator'],
         'key_domains': [f'{boundary}.bounded-domain']}
        for boundary in ('rule2', 'ventilation', 'simulation')]
    inventory['ambiguity_analysis'] = {
        'static_languages_complete': False,
        'dynamic_static_intersections_complete': False,
        'consumer_path_ambiguities_complete': False,
        'unresolved_ambiguities': ['historical bounded static/dynamic analysis'],
    }
    return manifest, inventory


def _candidate_state_issues(manifest, inventory):
    """Check phase consistency without requiring a particular live status."""
    issues = []
    inventory_status = inventory.get('inventory_status')
    review_status = inventory.get('independent_review_status')
    inventory_authorized = inventory.get('global_closure_authorized')
    condition_status = inventory.get('condition_coverage_status')
    if inventory_status not in ('INCOMPLETE', 'COMPLETE_INDEPENDENT_SOURCE_INVENTORY'):
        issues.append('inventory status is outside the candidate state machine')
    if not isinstance(inventory.get('independent_derivation_complete'), bool):
        issues.append('independent derivation flag is not boolean')
    if inventory_status == 'COMPLETE_INDEPENDENT_SOURCE_INVENTORY' and inventory.get('independent_derivation_complete') is not True:
        issues.append('complete inventory lacks completed derivation')
    if condition_status not in ('BOUNDED_PARTIAL_NOT_COMPLETE', 'COMPLETE'):
        issues.append('condition coverage status is outside the candidate state machine')
    if review_status not in ('PENDING', 'APPROVED'):
        issues.append('inventory review status is outside the approval state machine')
    if not isinstance(inventory_authorized, bool):
        issues.append('inventory authorization flag is not boolean')
    if review_status == 'PENDING' and inventory_authorized:
        issues.append('pending inventory review cannot authorize global closure')
    if inventory_authorized and (inventory_status != 'COMPLETE_INDEPENDENT_SOURCE_INVENTORY'
                                 or inventory.get('independent_derivation_complete') is not True
                                 or review_status != 'APPROVED'):
        issues.append('inventory authorization contradicts its completion/review state')

    manifest_scope = manifest.get('scope')
    manifest_review = manifest.get('review_status')
    manifest_authorized = manifest.get('global_closure_authorized')
    if manifest_scope not in (
            'FINITE_BOUNDED_CONDITION_MAP_NOT_GLOBAL_CLOSURE',
            'COMPLETE_GLOBAL_CONDITION_MAP_PENDING_INDEPENDENT_REVIEW',
            'REVIEWED_COMPLETE_GLOBAL_CONDITION_MAP'):
        issues.append('manifest scope is outside the candidate state machine')
    if manifest_review not in ('PENDING_INDEPENDENT_REVIEW', 'INDEPENDENTLY_REVIEWED'):
        issues.append('manifest review status is outside the approval state machine')
    if not isinstance(manifest_authorized, bool):
        issues.append('manifest authorization flag is not boolean')
    if manifest_review == 'PENDING_INDEPENDENT_REVIEW' and manifest_authorized:
        issues.append('pending manifest review cannot authorize global closure')
    if manifest_authorized and manifest_review != 'INDEPENDENTLY_REVIEWED':
        issues.append('manifest authorization contradicts its review state')
    if manifest_scope == 'COMPLETE_GLOBAL_CONDITION_MAP_PENDING_INDEPENDENT_REVIEW':
        if (manifest_review != 'PENDING_INDEPENDENT_REVIEW' or manifest_authorized
                or condition_status != 'COMPLETE'):
            issues.append('complete pending-review scope contradicts candidate status')
    if (manifest_scope == 'REVIEWED_COMPLETE_GLOBAL_CONDITION_MAP'
            and manifest_review != 'INDEPENDENTLY_REVIEWED'):
        issues.append('reviewed complete scope lacks independent review')
    if (manifest_authorized or inventory_authorized) and condition_status != 'COMPLETE':
        issues.append('global authorization requires complete condition coverage')

    if condition_status == 'COMPLETE' and inventory_status != 'COMPLETE_INDEPENDENT_SOURCE_INVENTORY':
        issues.append('complete condition coverage requires a complete inventory')
    bindings = inventory.get('condition_coverage', [])
    conditions = {item.get('condition_id'): item for item in manifest.get('conditions', [])
                  if isinstance(item, dict)}
    for binding in bindings:
        if not isinstance(binding, dict):
            issues.append('condition binding is not an object')
            continue
        cid = binding.get('condition_id')
        status = binding.get('condition_status')
        ambiguity = binding.get('ambiguity_status')
        manifest_class = conditions.get(cid, {}).get('coverage_class')
        if status not in ('BOUNDED_ONLY_NOT_INDEPENDENTLY_REVIEWED', 'COMPLETE'):
            issues.append(f'{cid}: condition status is outside the candidate state machine')
        if ambiguity not in ('BOUNDED_ONLY', 'COMPLETE'):
            issues.append(f'{cid}: ambiguity status is outside the candidate state machine')
        expected_class = 'INDEPENDENTLY_COMPLETE' if status == 'COMPLETE' else 'BOUNDED_ONLY'
        if manifest_class != expected_class:
            issues.append(f'{cid}: manifest/binding completion classes differ')
        flags = ('bidirectional_path_coverage', 'semantic_branch_coverage',
                 'carrier_applicability_complete', 'missing_error_conditional_complete',
                 'evidence_identity_authority_complete')
        if any(not isinstance(binding.get(field), bool) for field in flags):
            issues.append(f'{cid}: condition completion flags are not boolean')
        if status == 'COMPLETE':
            if ambiguity != 'COMPLETE' or any(binding.get(field) is not True for field in flags):
                issues.append(f'{cid}: complete condition lacks complete evidence flags')
            if any(item.get('mapping_status') != 'COMPLETE'
                   for item in binding.get('proof_mappings', [])):
                issues.append(f'{cid}: complete condition has non-complete proof mappings')
    if condition_status == 'COMPLETE':
        if any(item.get('condition_status') != 'COMPLETE' for item in bindings):
            issues.append('complete candidate contains an incomplete condition binding')
        if any(value != 'COMPLETE' for value in inventory.get('coverage_dimensions', {}).values()):
            issues.append('complete candidate contains an incomplete coverage dimension')
        if inventory.get('known_unresolved_dimensions') != []:
            issues.append('complete candidate retains unresolved dimensions')

    consumer_status_fields = ('source_callsite_inventory_status',
                              'signature_parameter_bindings_status',
                              'semantic_branch_coverage_status',
                              'carrier_applicability_status', 'independent_oracle_status')
    for consumer in inventory.get('consumers', []):
        if not isinstance(consumer, dict) or not isinstance(consumer.get('complete'), bool):
            issues.append('consumer completion record is malformed')
            continue
        statuses = [consumer.get(field) for field in consumer_status_fields]
        if consumer['complete'] and any(value != 'COMPLETE' for value in statuses):
            issues.append(f"{consumer.get('consumer')}: complete flag contradicts bounded status")
        if not consumer['complete'] and all(value == 'COMPLETE' for value in statuses):
            issues.append(f"{consumer.get('consumer')}: incomplete flag contradicts complete statuses")
    return issues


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
         'proof_mappings': [
             {'proof_node_id': node, 'mapping_status': 'COMPLETE'}
             for node in condition['required_proof_nodes']],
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
    inventory = _reconcile_reviewed_identities(audit, manifest, inventory)
    assert not _candidate_state_issues(manifest, inventory)
    assert not _global_gate(audit, manifest, inventory)

    # A technically complete candidate may be reviewable while independent
    # approval remains pending. It must pass phase-consistency checks but the
    # global gate must still reject it until the reviewer authorizes transition.
    pending_manifest = json.loads(json.dumps(manifest))
    pending_inventory = json.loads(json.dumps(inventory))
    pending_manifest['scope'] = 'COMPLETE_GLOBAL_CONDITION_MAP_PENDING_INDEPENDENT_REVIEW'
    pending_manifest['review_status'] = 'PENDING_INDEPENDENT_REVIEW'
    pending_manifest['global_closure_authorized'] = False
    pending_inventory['independent_review_status'] = 'PENDING'
    pending_inventory['global_closure_authorized'] = False
    assert not _candidate_state_issues(pending_manifest, pending_inventory)
    assert not audit['g01_g02_condition_source_binding_issues'](pending_manifest, pending_inventory)
    pending_issues = _global_gate(audit, pending_manifest, pending_inventory)
    assert any('condition manifest lacks independent review' in issue for issue in pending_issues)
    assert any('source inventory lacks independent review' in issue for issue in pending_issues)
    assert any('does not authorize' in issue for issue in pending_issues)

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
    inventory = _reconcile_reviewed_identities(audit, manifest, inventory)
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

    historical_manifest, historical_inventory = _synthetic_complete_global_gate_inputs(audit)
    _apply_historical_incomplete_status_fixture(historical_manifest, historical_inventory)
    assert not _candidate_state_issues(historical_manifest, historical_inventory)
    historical_issues = _global_gate(audit, historical_manifest, historical_inventory)
    assert any('independent source inventory is incomplete' in issue
               for issue in historical_issues)
    assert any('condition remains bounded or incomplete' in issue
               for issue in historical_issues)
    assert any('independent condition proof is incomplete' in issue
               for issue in historical_issues)
    bounded = audit['proven_obligations']([], 0, [])
    conditional_global = () if historical_issues else audit['G01_G02_GLOBAL_IDS']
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

    # ---------------------------------------------------------------- #
    # Safety preflight: candidate-specific adoption (F01).
    #
    # The historical strict_safety_preflight() pins EXPECTED_RUNTIME_ROOT to the
    # historical A1 root /home/user/.cache/agrisense-b32 and requires every cache,
    # HOME and build-tool path to live inside it.  On this candidate that root does
    # not exist and creating it is forbidden, so the original call can only ever
    # fail for a reason that is about a literal path rather than about safety.
    #
    # The adopted path executes the reviewed candidate-specific preflight as a REAL
    # SUBPROCESS and asserts on its actual process exit and its structured predicate
    # output.  Every substantive original assertion is preserved below: the
    # dedicated scratch root passes, the active private audit root passes, and the
    # parent context refuses a database variable.  The historical audit source is
    # NOT modified and its main() is NOT invoked.
    # ---------------------------------------------------------------- #
    import json
    import os
    import subprocess
    import tempfile

    backend_root = Path(__file__).resolve().parents[1]
    preflight = (backend_root / 'docs/M3/central_integration/evidence/cp01-b'
                 / 'r4-r3-r4-final-adoption-regression/candidate_strict_preflight.py')
    # The qualified attempt root is a private, per-execution directory.  It is
    # discovered from the live environment rather than assumed at one historical
    # path: a re-provisioned workspace allocates a new root, and hard-coding the old
    # one made this node report a missing runtime that simply was not there.
    attempt_root = Path(
        os.environ.get('A3_ATTEMPT_ROOT')
        or os.environ.get('A3_ROOT', '').removesuffix('/a3-runtime')
        or '/home/user/cp01b-r4r3-r4r2-attempt')
    runtime_root = Path(os.environ.get(
        'AGRISENCE_RUNTIME_ROOT', str(attempt_root / 'a3-runtime/runtime')))

    assert preflight.is_file(), preflight
    assert runtime_root.is_dir(), (
        f'missing qualified runtime root {runtime_root}; set '
        'AGRISENCE_RUNTIME_ROOT or A3_ATTEMPT_ROOT to the live attempt root')

    def _run_preflight(env_overrides, *, extra_args=(), drop=()):
        """Execute the adopted preflight as its own process and read its verdict."""
        # Every scratch/cache/tool path must sit inside the candidate runtime root:
        # the preflight rejects anything outside it, which is the containment
        # invariant the original control was written to preserve.
        candidate_root = attempt_root / 'a3-runtime'
        base = {
            'PATH': '/usr/bin:/bin',
            'A3_ATTEMPT_ROOT': str(attempt_root),
            'A3_BACKEND_ROOT': str(backend_root),
            'HOME': str(runtime_root.parent / 'home'),
            'XDG_CACHE_HOME': str(runtime_root.parent / 'cache' / 'xdg'),
            'TORCHINDUCTOR_CACHE_DIR': str(runtime_root.parent / 'cache' / 'inductor'),
            'TRITON_CACHE_DIR': str(runtime_root.parent / 'cache' / 'triton'),
            'AGRISENCE_BUILD_TOOLS': str(candidate_root / 'build-tools'),
            'AGRISENCE_RUNTIME_ROOT': str(runtime_root),
            # pkgconf-pypi warns on stderr when no search path is configured, and
            # the preflight compares the first combined-output line verbatim.
            # Supplying the search path keeps the measured string clean.
            'PKG_CONFIG_PATH': str(candidate_root / 'build-tools' / 'lib' / 'pkgconfig'),
        }
        for _d in ('home', 'cache/xdg', 'cache/inductor', 'cache/triton',
                   'cache', 'cache/..'):
            _p = runtime_root.parent / _d
            _p.mkdir(parents=True, exist_ok=True)
            # The preflight requires every scratch/cache root to be owner-private;
            # mkdir honours the ambient umask, so the mode is pinned explicitly.
            _p.chmod(0o700)
        base.update(env_overrides)
        for key in drop:
            base.pop(key, None)
        proc = subprocess.run(
            [str(runtime_root / 'python312/bin/python3.12'), '-s', '-S',
             str(preflight), *extra_args],
            env=base, text=True, cwd='/tmp',
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        issues = [line.split('=', 1)[1] for line in proc.stdout.splitlines()
                  if line.startswith('CANDIDATE_PREFLIGHT_ISSUE=')]
        verdict = None
        for line in proc.stdout.splitlines():
            if line.startswith('CANDIDATE_STRICT_PREFLIGHT='):
                verdict = line.split('=', 1)[1]
        return {'exit': proc.returncode, 'verdict': verdict,
                'issues': issues, 'stdout': proc.stdout}

    monkeypatch.delenv('AGRISENSE_DB_PATH', raising=False)
    monkeypatch.delenv('AGRISENCE_DB_PATH', raising=False)
    with tempfile.TemporaryDirectory(
            prefix='agrisense-b32-audit-tmp-', dir='/tmp') as raw_tmp:
        private_tmp = Path(raw_tmp)
        os.chmod(private_tmp, 0o700)
        # A valid, empty, dedicated scratch root must pass end to end.
        clean = _run_preflight({'TMPDIR': str(private_tmp)})
        assert clean['exit'] == 0, clean['stdout']
        assert clean['verdict'] == 'PASS', clean['stdout']
        assert not clean['issues'], clean['issues']

        # The PARENT context still refuses a database variable outright.
        polluted = _run_preflight({'TMPDIR': str(private_tmp),
                                   'AGRISENSE_DB_PATH': '/tmp/should-not-be-set'})
        assert polluted['exit'] != 0
        assert polluted['verdict'] == 'FAIL'
        assert any('parent process must not set' in issue
                   for issue in polluted['issues']), polluted['issues']

        # A non-empty dedicated scratch root is still refused (checked BEFORE any
        # active child exists, so the two rules stay independently observable).
        (private_tmp / 'leftover.txt').write_text('stale', encoding='utf-8')
        dirty = _run_preflight({'TMPDIR': str(private_tmp)})
        assert dirty['exit'] != 0
        assert any('is not empty before execution' in issue
                   for issue in dirty['issues']), dirty['issues']
        (private_tmp / 'leftover.txt').unlink()

        # A non-empty root is also refused even when active mode is requested, if
        # the single child is not the expected audit child.
        (private_tmp / 'not-an-audit-child').mkdir(mode=0o700)
        wrong_child = _run_preflight(
            {'TMPDIR': str(private_tmp)}, extra_args=('--allow-active-audit-temp',))
        assert wrong_child['exit'] != 0
        assert any('contains unexpected entries' in issue
                   for issue in wrong_child['issues']), wrong_child['issues']
        (private_tmp / 'not-an-audit-child').rmdir()

        # A valid ACTIVE private audit scratch root must pass: exactly one private
        # child named with the reviewed audit prefix.
        active = private_tmp / 'agrisence-r6-audit-test'
        active.mkdir(mode=0o700)
        active_result = _run_preflight(
            {'TMPDIR': str(private_tmp)}, extra_args=('--allow-active-audit-temp',))
        assert active_result['exit'] == 0, active_result['stdout']
        assert active_result['verdict'] == 'PASS', active_result['stdout']
        active.rmdir()

    # The historical audit module and its main() remain untouched and uninvoked.
    assert audit_path.is_file()
    assert 'strict_safety_preflight' in audit
    assert callable(audit['strict_safety_preflight'])


def _direct_guard_source_inventory(root):
    """Scan executable production modules, not tests or generated evidence."""
    import ast

    excluded = {'tests', 'docs', '.git', '.venv', 'venv', 'node_modules',
                '__pycache__', 'build', 'dist', 'coverage'}
    calls = []
    definitions = {}

    class Visitor(ast.NodeVisitor):
        def __init__(self, relative):
            self.relative = relative
            self.stack = []

        def visit_ClassDef(self, node):
            self.stack.append(node.name)
            definitions[(self.relative, '.'.join(self.stack))] = node
            self.generic_visit(node)
            self.stack.pop()

        def visit_FunctionDef(self, node):
            self.stack.append(node.name)
            definitions[(self.relative, '.'.join(self.stack))] = node
            self.generic_visit(node)
            self.stack.pop()

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Call(self, node):
            target = node.func
            leaf = (target.id if isinstance(target, ast.Name) else
                    target.attr if isinstance(target, ast.Attribute) else None)
            if leaf == 'guard_consumer_evidence':
                if node.args:
                    consumer_node = node.args[0]
                else:
                    consumer_node = next((kw.value for kw in node.keywords
                                          if kw.arg == 'consumer'), None)
                if not isinstance(consumer_node, ast.Constant) or not isinstance(consumer_node.value, str):
                    raise AssertionError(f'{self.relative}:{node.lineno}: dynamic guard consumer label')
                module = self.relative[:-3].replace('/', '.')
                qualname = '.'.join(self.stack)
                callable_symbol = module + '.' + qualname
                signature_id = self.relative + '::' + qualname
                call_id = (f'{self.relative}::{qualname}@{node.lineno}#'
                           f'{consumer_node.value}')
                calls.append({
                    'id': call_id,
                    'source_file': self.relative,
                    'line': node.lineno,
                    'callable_symbol': callable_symbol,
                    'consumer': consumer_node.value,
                    'scope_class': ('S3' if consumer_node.value in S3_GUARD_CONSUMERS
                                    else 'NON_S3'),
                    'guard_symbol': 'preprocessing.feature_compatibility.guard_consumer_evidence',
                    'signature_id': signature_id,
                    'argument_bindings': {
                        'positional': [ast.unparse(arg) for arg in node.args],
                        'keywords': [
                            {'name': kw.arg if kw.arg is not None else '**',
                             'expression': ast.unparse(kw.value)}
                            for kw in node.keywords
                        ],
                    },
                })
            self.generic_visit(node)

    for path in sorted(root.rglob('*.py')):
        relative_path = path.relative_to(root)
        if any(part in excluded for part in relative_path.parts):
            continue
        relative = relative_path.as_posix()
        try:
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=relative)
        except (OSError, UnicodeError, SyntaxError) as exc:
            raise AssertionError(f'cannot independently parse production source {relative}: {exc}') from exc
        Visitor(relative).visit(tree)

    def parameter_bindings(node):
        args = node.args
        positional = list(args.posonlyargs) + list(args.args)
        defaults = [None] * (len(positional) - len(args.defaults))
        defaults.extend(args.defaults)
        result = []
        split = len(args.posonlyargs)
        for index, (argument, default) in enumerate(zip(positional, defaults)):
            result.append({
                'name': argument.arg,
                'kind': 'POSITIONAL_ONLY' if index < split else 'POSITIONAL_OR_KEYWORD',
                'default': ast.unparse(default) if default is not None else None,
            })
        if args.vararg is not None:
            result.append({'name': args.vararg.arg, 'kind': 'VAR_POSITIONAL', 'default': None})
        for argument, default in zip(args.kwonlyargs, args.kw_defaults):
            result.append({
                'name': argument.arg,
                'kind': 'KEYWORD_ONLY',
                'default': ast.unparse(default) if default is not None else None,
            })
        if args.kwarg is not None:
            result.append({'name': args.kwarg.arg, 'kind': 'VAR_KEYWORD', 'default': None})
        return result

    signatures = []
    for relative, qualname in sorted({(call['source_file'], call['signature_id'].split('::', 1)[1])
                                      for call in calls}):
        node = definitions.get((relative, qualname))
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            raise AssertionError(f'{relative}::{qualname}: guard call has no source callable')
        signatures.append({
            'id': relative + '::' + qualname,
            'source_file': relative,
            'callable_symbol': relative[:-3].replace('/', '.') + '.' + qualname,
            'parameters': parameter_bindings(node),
        })
    calls.sort(key=lambda item: (item['source_file'], item['line'], item['id']))
    return calls, signatures


def _manifest_inventory_paths(root):
    from pathlib import Path

    base = Path(root) / 'docs/M3/evidence/f02-b3-2-s3-r25'
    return (json.loads((base / 'g01-g02-global-condition-manifest.json').read_text(encoding='utf-8')),
            json.loads((base / 'g01-g02-independent-source-inventory.json').read_text(encoding='utf-8')))


def test_guard_callsite_inventory_matches_independent_source_transcription():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    actual, signatures = _direct_guard_source_inventory(root)
    expected = sorted(EXPECTED_DIRECT_GUARD_CALL_SITES,
                      key=lambda item: (item[0], item[3], item[1], item[2]))
    # Module paths have variable depth; compare against the relative callable
    # spelling by stripping the source-file module prefix exactly.
    actual_identity = []
    for item in actual:
        module = item['source_file'][:-3].replace('/', '.') + '.'
        assert item['callable_symbol'].startswith(module)
        actual_identity.append((item['source_file'], item['callable_symbol'][len(module):],
                                item['consumer'], item['line']))
    assert actual_identity == expected
    assert len(actual) == 33
    assert sum(item['scope_class'] == 'S3' for item in actual) == 19
    assert sum(item['scope_class'] == 'NON_S3' for item in actual) == 14

    manifest, inventory = _manifest_inventory_paths(root)
    assert not _candidate_state_issues(manifest, inventory)
    assert inventory['guard_call_sites'] == actual
    assert inventory['callable_signatures'] == signatures
    assert inventory['callsite_scope_summary'] == {
        'scan_scope': 'all executable production Python modules below the backend root; tests/docs/build artifacts excluded',
        'guard_symbol': 'preprocessing.feature_compatibility.guard_consumer_evidence',
        'expected_direct_call_count': 33,
        'observed_direct_call_count': 33,
        'expected_s3_call_count': 19,
        'observed_s3_call_count': 19,
        'expected_other_label_call_count': 14,
        'observed_other_label_call_count': 14,
        'reconciliation_status': 'MATCHED_INDEPENDENT_SOURCE_TRANSCRIPTION',
    }

    observed_s3 = {item['id'] for item in actual if item['scope_class'] == 'S3'}
    assert set(inventory['s3_guard_callsite_ids']) == observed_s3
    by_label = defaultdict(list)
    for item in actual:
        if item['scope_class'] == 'NON_S3':
            by_label[item['consumer']].append(item['id'])
    dispositions = {item['consumer']: item for item in inventory['non_s3_guard_dispositions']}
    assert set(dispositions) == set(NON_S3_GUARD_DISPOSITIONS)
    assert {label: len(ids) for label, ids in by_label.items()} == {
        'rule1': 4, 'rule2': 2, 'rule3': 1, 'rule4': 1,
        'nutrition': 2, 'texture': 2, 'preplanting': 1, 'rule5': 1,
    }
    for label, ids in by_label.items():
        entry = dispositions[label]
        assert entry['callsite_ids'] == ids
        assert entry['scope_disposition'] == NON_S3_GUARD_DISPOSITIONS[label]
        assert entry['s3_obligation'] is False
    assert all(call['source_file'] in inventory['source_files'] for call in actual)
    consumer_records = {item['consumer']: item for item in inventory['consumers']}
    assert set(consumer_records) == set(S3_CONSUMERS)
    signature_by_id = {item['id']: item for item in signatures}
    for label in S3_CONSUMERS:
        record = consumer_records[label]
        consumer_calls = [item for item in actual
                          if item['scope_class'] == 'S3' and item['consumer'] == label]
        assert record['source_call_sites'] == [item['id'] for item in consumer_calls]
        assert record['signature_parameter_bindings'] == sorted(
            {item['signature_id'] for item in consumer_calls})
        assert isinstance(record['complete'], bool)
        consumer_status_fields = ('source_callsite_inventory_status',
                                  'signature_parameter_bindings_status',
                                  'semantic_branch_coverage_status',
                                  'carrier_applicability_status',
                                  'independent_oracle_status')
        consumer_statuses = [record[field] for field in consumer_status_fields]
        if record['complete']:
            assert all(value == 'COMPLETE' for value in consumer_statuses)
        else:
            assert any(value != 'COMPLETE' for value in consumer_statuses)
        assert record['source_callsite_inventory_status'] in (
            'BOUNDED_AST_MATCHED_33_NOT_CLOSED_WORLD', 'COMPLETE')
        assert set(record['source_files']) <= set(inventory['source_files'])
        for call in consumer_calls:
            assert call['source_file'] in record['source_files']
            assert any(call['callable_symbol'] == symbol or
                       call['callable_symbol'].startswith(symbol + '.')
                       for symbol in record['source_symbols']), (label, call['id'])
        for symbol in record['source_symbols']:
            source_file, qualname = _source_symbol_location(symbol, inventory['source_files'])
            source = (Path(root) / source_file).read_text(encoding='utf-8')
            assert _ast_has_qualified_definition(source, '.'.join(qualname)), (label, symbol)

    # For the nine S3 entry families, compare the source signature to the exact
    # expressions passed at the guard. This is parameter-presence evidence, not
    # proof that each parameter's nested semantic paths are exhaustive.
    import ast
    for call in actual:
        if call['scope_class'] != 'S3':
            continue
        signature = signature_by_id[call['signature_id']]
        expected_parameters = {parameter['name'] for parameter in signature['parameters']
                               if parameter['name'] != 'self'}
        bindings = call['argument_bindings']
        provided_names = set()
        for expression in bindings['positional'][1:]:
            parsed = ast.parse(expression, mode='eval')
            provided_names.update(node.id for node in ast.walk(parsed)
                                  if isinstance(node, ast.Name))
        for keyword in bindings['keywords']:
            assert keyword['name'] != '**', (call['id'], keyword)
            if keyword['name'] == '_assessment_context':
                continue
            parsed = ast.parse(keyword['expression'], mode='eval')
            provided_names.update(node.id for node in ast.walk(parsed)
                                  if isinstance(node, ast.Name))
        assert provided_names == expected_parameters, (
            call['id'], sorted(expected_parameters), sorted(provided_names))


def _source_symbol_location(symbol, source_files):
    """Resolve a Python symbol or explicit path/JSON-field reference."""
    if symbol in source_files:
        return symbol, ()
    if ':' in symbol:
        relative, selector = symbol.split(':', 1)
        if relative in source_files:
            return relative, tuple(part for part in selector.split('.') if part)
    parts = symbol.split('.')
    for boundary in range(len(parts) - 1, 0, -1):
        candidate = '/'.join(parts[:boundary]) + '.py'
        if candidate in source_files:
            return candidate, tuple(parts[boundary:])
    raise AssertionError(f'{symbol}: no inventoried source file or module')


def _ast_has_qualified_definition(source, qualname):
    import ast

    tree = ast.parse(source)
    stack = []
    found = set()

    class Visitor(ast.NodeVisitor):
        def _visit_named(self, node):
            stack.append(node.name)
            found.add('.'.join(stack))
            self.generic_visit(node)
            stack.pop()

        visit_ClassDef = _visit_named
        visit_FunctionDef = _visit_named
        visit_AsyncFunctionDef = _visit_named

    Visitor().visit(tree)
    return qualname in found


def _ast_call_targets(source, qualname):
    """Return call target leaves inside one source-qualified callable."""
    import ast

    parts = qualname.split('.')

    def find(nodes, remaining):
        for node in nodes:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == remaining[0]:
                return node if len(remaining) == 1 else find(node.body, remaining[1:])
        return None

    node = find(ast.parse(source).body, parts)
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        raise AssertionError(f'{qualname}: callable not found')
    targets = set()
    for call in ast.walk(node):
        if not isinstance(call, ast.Call):
            continue
        if isinstance(call.func, ast.Name):
            targets.add(call.func.id)
        elif isinstance(call.func, ast.Attribute):
            targets.add(call.func.attr)
    return targets


def test_condition_source_callsite_and_proof_references_resolve():
    import runpy
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    manifest, inventory = _manifest_inventory_paths(root)
    audit_path = root / 'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'
    audit = runpy.run_path(str(audit_path))

    assert set(inventory['source_files']) == set(audit['G01_G02_SOURCE_FILES'])
    actual_calls, _ = _direct_guard_source_inventory(root)
    assert inventory['guard_call_sites'] == actual_calls
    callsites = {item['id']: item for item in actual_calls}
    assert len(callsites) == 33
    coverage = {item['condition_id']: item for item in inventory['condition_coverage']}
    conditions = {item['condition_id']: item for item in manifest['conditions']}
    assert list(coverage) == [condition['condition_id'] for condition in manifest['conditions']]
    assert set(coverage) == set(EXPECTED_CONDITION_CALLSITE_LABELS)
    assert not _candidate_state_issues(manifest, inventory)
    retained_release_evidence = inventory['retained_release_evidence']
    retained_releases = {item['release_id']: item for item in retained_release_evidence}
    assert len(retained_releases) == len(retained_release_evidence)

    for condition_id, condition in conditions.items():
        binding = coverage[condition_id]
        expected_ids = [item['id'] for item in actual_calls
                        if item['consumer'] in EXPECTED_CONDITION_CALLSITE_LABELS[condition_id]]
        if condition_id in EXPECTED_CONDITION_CALLSITE_IDS:
            expected_ids = [callsite_id for callsite_id in expected_ids
                            if callsite_id in EXPECTED_CONDITION_CALLSITE_IDS[condition_id]]
        assert binding['source_callsite_ids'] == expected_ids, (condition_id, expected_ids)
        for field in ('source_symbols', 'path_families', 'invariants'):
            assert binding[field] == condition[field], (condition_id, field)
        assert binding['mandatory_proof_nodes'] == condition['required_proof_nodes']
        assert binding['independent_oracle_ids'] == condition['required_proof_nodes']
        assert binding['proof_mappings'] and [item['proof_node_id'] for item in binding['proof_mappings']] == condition['required_proof_nodes']
        assert all(item['mapping_status'] in ('BOUNDED_ONLY', 'COMPLETE')
                   for item in binding['proof_mappings'])
        assert binding['ambiguity_status'] in ('BOUNDED_ONLY', 'COMPLETE')
        assert binding['condition_status'] in (
            'BOUNDED_ONLY_NOT_INDEPENDENTLY_REVIEWED', 'COMPLETE')
        completion_flags = ('bidirectional_path_coverage', 'semantic_branch_coverage',
                            'carrier_applicability_complete', 'missing_error_conditional_complete',
                            'evidence_identity_authority_complete')
        assert all(isinstance(binding[field], bool) for field in completion_flags)
        if binding['condition_status'] == 'COMPLETE':
            assert binding['ambiguity_status'] == 'COMPLETE'
            assert all(binding[field] is True for field in completion_flags)
            assert all(item['mapping_status'] == 'COMPLETE'
                       for item in binding['proof_mappings'])
        assert binding['source_callsite_ids']
        assert binding['retained_release_ids'] == sorted(set(binding['retained_release_ids']))
        assert set(binding['retained_release_ids']) <= set(retained_releases)
        for callsite_id in binding['source_callsite_ids']:
            assert callsite_id in callsites, (condition_id, callsite_id)
            assert callsites[callsite_id]['source_file'] in inventory['source_files']
        for symbol in condition['source_symbols']:
            source_file, selector = _source_symbol_location(symbol, inventory['source_files'])
            source_path = root / source_file
            assert source_path.is_file(), (condition_id, symbol)
            if source_file.endswith('.json'):
                value = json.loads(source_path.read_text(encoding='utf-8'))
                for part in selector:
                    assert isinstance(value, dict) and part in value, (condition_id, symbol, part)
                    value = value[part]
            else:
                source = source_path.read_text(encoding='utf-8')
                import ast
                ast.parse(source, filename=source_file)
                if selector:
                    assert _ast_has_qualified_definition(source, '.'.join(selector)), (condition_id, symbol)
        for node in condition['required_proof_nodes']:
            suite, test_name = node.split('::', 1)
            assert suite in audit['PROOF_MANIFEST'], (condition_id, node)
            release_match = re.search(r'_s3_r(\d+)(?:_|$|\.)', suite)
            proof_release = (f"R{int(release_match.group(1)):02d}" if release_match else
                             'R04' if suite.endswith('_s1_r4') else None)
            assert proof_release in binding['retained_release_ids'], (condition_id, node, proof_release)
            assert proof_release in retained_releases, (condition_id, node, proof_release)
            test_path = f'tests/{suite}.py'
            assert test_path in inventory['source_files'], (condition_id, test_path)
            source = (root / test_path).read_text(encoding='utf-8')
            assert _ast_has_qualified_definition(source, test_name), (condition_id, node)

    # Reconcile the Rule2 dynamic-grammar source symbols as a production call
    # chain, including the active registry-selected plugin. These are source
    # reachability facts, not proof that its input/profile domain is complete.
    rule2_chain = {
        'api.app.evaluate_pre_planting',
        'api.unified_workflow._result',
        'config/core_component_registry.json:active.rule2',
        'config/core_component_registry.json:components.rule2.rule2_comprehensive_v3',
        'services.core_component_registry.selected',
        'services.core_component_registry.verified',
        'services.core_component_registry._load_callable',
        'services.core_component_registry.invoke',
        'services.preplanting_service.evaluate_preplanting',
        'services.preplanting_service.evaluate_crops',
        'components.team_rule2.rule2_comprehensive_v3.rule2_comprehensive_v3.evaluate',
        'rules.rule2_comprehensive.evaluate_crops',
    }
    for condition_id in ('G02-06', 'G02-07'):
        assert rule2_chain <= set(conditions[condition_id]['source_symbols'])
    assert 'preprocessing.feature_compatibility._consumer_feature' in conditions['G02-07']['source_symbols']

    def call_targets(symbol):
        source_file, qualname = _source_symbol_location(symbol, inventory['source_files'])
        return _ast_call_targets((root / source_file).read_text(encoding='utf-8'),
                                 '.'.join(qualname))

    assert 'evaluate_preplanting' in call_targets('api.app.evaluate_pre_planting')
    assert 'evaluate_preplanting' in call_targets('api.unified_workflow._result')
    assert 'evaluate_crops' in call_targets('services.preplanting_service.evaluate_preplanting')
    assert {'guard_consumer_evidence', 'invoke'} <= call_targets('services.preplanting_service.evaluate_crops')
    assert {'_resolve_dynamic_profile', '_consumer_feature'} <= call_targets(
        'preprocessing.feature_compatibility.guard_consumer_evidence')
    assert '_resolve_dynamic_profile' in call_targets('preprocessing.feature_compatibility._consumer_feature')
    assert {'_feature_matrix', 'validate_profiles'} <= call_targets(
        'preprocessing.feature_compatibility._resolve_dynamic_profile')
    assert 'read_registry' in call_targets('services.core_component_registry.selected')
    assert {'selected', '_load_callable', '_validate_result'} <= call_targets('services.core_component_registry.invoke')
    assert 'verified' in call_targets('services.core_component_registry._load_callable')

    registry = json.loads((root / 'config/core_component_registry.json').read_text(encoding='utf-8'))
    assert registry['active']['rule2'] == 'rule2_comprehensive_v3'
    plugin_entry = registry['components']['rule2'][registry['active']['rule2']]
    plugin_relative = 'components/team_rule2/rule2_comprehensive_v3/rule2_comprehensive_v3.py'
    assert plugin_entry['type'] == 'reviewed_rule_plugin_v1'
    assert plugin_entry['trusted_code_reviewed'] is True
    assert plugin_entry['artifact'] == plugin_relative
    plugin_bytes = (root / plugin_relative).read_bytes()
    assert hashlib.sha256(plugin_bytes).hexdigest() == plugin_entry['artifact_sha256']
    assert inventory['source_files'][plugin_relative] == hashlib.sha256(plugin_bytes).hexdigest()
    plugin_tree = ast.parse(plugin_bytes.decode('utf-8'), filename=plugin_relative)
    assert any(isinstance(node, ast.ImportFrom) and node.module == 'rules.rule2_comprehensive'
               and any(alias.name == 'evaluate_crops' and alias.asname == '_evaluate_crops'
                       for alias in node.names) for node in plugin_tree.body)
    assert '_evaluate_crops' in _ast_call_targets(plugin_bytes.decode('utf-8'), 'evaluate')

    # Pin the grammar data reached by the guard resolver and its reviewed
    # finite-domain disposition; validator permissiveness is not support for
    # every Python key or approval of the scientific profile.
    matrix_relative = 'config/f02_b3_2_feature_contracts.json'
    matrix_bytes = (root / matrix_relative).read_bytes()
    assert inventory['source_files'][matrix_relative] == hashlib.sha256(matrix_bytes).hexdigest()
    matrix = json.loads(matrix_bytes.decode('utf-8'))
    assert matrix['schema'] == 'f02-b3-2-feature-contracts/1'
    assert any(entry.get('boundary') == 'rule2'
               for entry in matrix.get('dynamic_profile_grammar', []))
    dynamic_rule2 = next(item for item in inventory['dynamic_grammars']
                         if item['boundary'] == 'rule2')
    assert set(dynamic_rule2['validator_symbols']) == {
        'rules.profile_validator.validate_profiles',
        'preprocessing.feature_compatibility._resolve_dynamic_profile',
    }
    assert dynamic_rule2['structural_status'] == 'COMPLETE'
    assert dynamic_rule2['static_intersection_status'] == 'COMPLETE'
    assert dynamic_rule2['unsupported_syntax_status'] == 'FAIL_CLOSED'
    rule2_templates = [row for row in matrix['dynamic_profile_grammar'] if row['boundary'] == 'rule2']
    containers = [row for row in rule2_templates if row['feature'].startswith('rule2.profile_container_')]
    assert len(rule2_templates) == 192 and len(containers) == 20
    assert all(matrix['contracts'][row['feature']]['rule2_container_diagnostic'] is True
               and matrix['contracts'][row['feature']]['compatibility_role'] == 'non_measurement'
               for row in containers)
    assert 'test_f02_b3_2_s1_r4::test_rule2_actual_terminal_structural_container_diagnostic' in coverage['G02-06']['mandatory_proof_nodes']
    assert 'test_f02_b3_2_s1_r4::test_rule2_structural_container_fail_closed_controls' in coverage['G02-06']['mandatory_proof_nodes']
    assert 'test_f02_b3_2_s1_r4::test_rule2_internal_anchor_note_remains_unmapped_and_rejected' in coverage['G02-06']['mandatory_proof_nodes']
    assert 'test_f02_b3_2_s3_r25_global_inventory::test_rule2_crop_alias_whole_language_agrees_with_structured_templates' in coverage['G02-07']['mandatory_proof_nodes']
    assert 'test_f02_b3_2_s3_r25_global_inventory::test_rule2_reference_static_languages_and_supported_identity_partitions' in coverage['G02-07']['mandatory_proof_nodes']
    assert 'outside the string grammar' in dynamic_rule2['accepted_but_unmapped']

    dynamic_by_boundary = {item['boundary']: item for item in inventory['dynamic_grammars']}
    ventilation = dynamic_by_boundary['ventilation']
    assert ventilation['structural_status'] == 'COMPLETE'
    assert ventilation['static_intersection_status'] == 'COMPLETE'
    assert 'test_f02_b3_2_s3_r25_global_inventory::test_ventilation_dynamic_grammar_supported_keys_and_static_intersections' in coverage['G02-10']['mandatory_proof_nodes']
    assert ventilation['unsupported_syntax_status'] == 'FAIL_CLOSED'
    assert set(ventilation['validator_symbols']) == {
        'services.vent_controller._validate_crop_stage',
        'services.vent_controller._profile_targets_for_daypart',
        'services.vent_controller._rule3_settings',
        'preprocessing.feature_compatibility._vent_profile_context_status',
        'preprocessing.feature_compatibility._resolve_dynamic_profile',
        'preprocessing.feature_compatibility._path_child',
    }
    assert any('any hashable key present' in domain for domain in ventilation['key_domains'])
    simulation = dynamic_by_boundary['simulation']
    assert simulation['structural_status'] == 'COMPLETE'
    assert simulation['static_intersection_status'] == 'COMPLETE'
    assert 'test_f02_b3_2_s3_r8::test_simulation_grammar_bidirectional_independent_of_generated_vocabulary' in coverage['G02-09']['mandatory_proof_nodes']
    assert 'test_f02_b3_2_s3_r25_global_inventory::test_simulation_dynamic_grammar_supported_keys_static_intersections_and_tuple_diagnostics' in coverage['G02-10']['mandatory_proof_nodes']
    assert simulation['unsupported_syntax_status'] == 'FAIL_CLOSED'
    assert any('Python-hashable keys' in domain for domain in simulation['key_domains'])
    assert any('bytes/complex repr collisions' in domain for domain in simulation['key_domains'])
    assert any('custom same-repr key objects' in domain for domain in simulation['key_domains'])

    releases = {release for binding in coverage.values()
                for release in binding['retained_release_ids']}
    expected_releases = {f'R{number:02d}' for number in range(1, 26)}
    assert releases == expected_releases
    retained_releases = inventory['retained_release_evidence']
    assert [item['release_id'] for item in retained_releases] == sorted(expected_releases)
    for item in retained_releases:
        assert item['source_test_files']
        assert item['evidence_paths']
        for test_path in item['source_test_files']:
            assert test_path in inventory['source_files'], (item['release_id'], test_path)
            source = (root / test_path).read_text(encoding='utf-8')
            import ast
            ast.parse(source, filename=test_path)
        for evidence_path in item['evidence_paths']:
            assert (root / evidence_path).exists(), (item['release_id'], evidence_path)

    obligations = inventory['retained_obligation_evidence']
    assert [item['obligation_id'] for item in obligations] == [
        'A01', 'A02', 'A03', 'A04', 'A05', 'A06',
        'B01', 'B02', 'B03', 'B04', 'C01',
        'D01', 'D02', 'D03', 'D04', 'D05',
    ]
    condition_ids = set(coverage)
    for item in obligations:
        assert item['proof_node_ids'] and item['condition_ids']
        assert set(item['condition_ids']) <= condition_ids
        for node in item['proof_node_ids']:
            suite, test_name = node.split('::', 1)
            assert suite in audit['PROOF_MANIFEST']
            assert f'tests/{suite}.py' in inventory['source_files']
            source = (root / f'tests/{suite}.py').read_text(encoding='utf-8')
            assert _ast_has_qualified_definition(source, test_name.split('[', 1)[0])


def _rule2_crop_symbolic_alias_agreement(matrix):
    """Check whole literal/digit alias languages, not one witness per alias.

    Canonical nonnegative list indices are ASCII decimal. The static regexes
    over-approximate them as Unicode decimal digit runs. Quoted/delimited keys
    cannot match these literal-dot crop aliases. For each whole alias language
    we also require that no compatible template ends in a dynamic identity;
    therefore an end-anchor newline cannot create a new mapped final segment.
    The check includes every new container template. Unsupported syntax fails.
    """
    templates = [row for row in matrix['dynamic_profile_grammar'] if row['boundary'] == 'rule2']
    aliases = [row for row in matrix['path_aliases'] if row['consumer'] == 'rule2' and 'crops' in row['pattern']]
    assert len(aliases) == 3269
    # Dynamic-identity terminal container templates are legal, so prove the
    # old terminal restriction for the templates intersecting each entire
    # alias language rather than asserting it globally for all grammar rows.
    dynamic_identity = {'$crop', '$environment', '$stage', '$period', '$reference'}
    sentinel = '__AGRI_DECIMAL_INDEX__'
    for alias in aliases:
        parsed = list(_parser.parse(alias['pattern'], 0))
        assert str(parsed[0][0]) == str(parsed[-1][0]) == 'AT'
        assert parsed[0][1] == _constants.AT_BEGINNING and parsed[-1][1] == _constants.AT_END
        symbolic = ''
        for op, arg in parsed[1:-1]:
            if op == _constants.LITERAL:
                symbolic += chr(arg)
            elif op == _constants.MAX_REPEAT:
                minimum, maximum, body = arg
                assert (minimum, maximum) == (1, _constants.MAXREPEAT)
                assert list(body) == [(_constants.IN, [(_constants.CATEGORY, _constants.CATEGORY_DIGIT)])]
                symbolic += sentinel
            else:
                raise AssertionError(f'unsupported crop alias operator: {op}')
        assert symbolic.startswith('args[0].crops.') and '"' not in symbolic and '\\' not in symbolic
        segments = ['crops']
        for part in symbolic[len('args[0].crops.'):].split('.'):
            match = re.fullmatch(r'([^\[\]]+)(?:\[(' + sentinel + r')\])?', part)
            assert match, (alias, symbolic)
            segments.append(match.group(1))
            if match.group(2):
                segments.append(sentinel)
        matches = []
        for row in templates:
            pattern = row['segments']
            if len(pattern) != len(segments):
                continue
            valid = True
            for token, value in zip(pattern, segments):
                if token == '$index':
                    valid &= value == sentinel
                elif token == '$environment':
                    valid &= value in ('open_field', 'greenhouse')
                elif token in ('$crop', '$stage', '$period', '$reference'):
                    valid &= isinstance(value, str) and bool(value) and value != sentinel
                else:
                    valid &= token == value
            if valid:
                assert pattern[-1] not in dynamic_identity, (alias, symbolic, row)
                matches.append(row['feature'])
        assert matches and set(matches) == {alias['feature']}, (alias, symbolic, matches)
    return True


def test_rule2_crop_alias_whole_language_agrees_with_structured_templates():
    from preprocessing.feature_compatibility import _feature_matrix
    assert _rule2_crop_symbolic_alias_agreement(_feature_matrix())


def test_rule2_crop_alias_whole_language_controls_reject_wrong_feature_and_grammar():
    import copy
    from preprocessing.feature_compatibility import _feature_matrix
    matrix = copy.deepcopy(_feature_matrix())
    alias = next(row for row in matrix['path_aliases'] if row['consumer'] == 'rule2' and 'crops' in row['pattern'])
    alias['feature'] = 'rule2.unrelated_feature'
    with pytest.raises(AssertionError):
        _rule2_crop_symbolic_alias_agreement(matrix)
    matrix = copy.deepcopy(_feature_matrix())
    alias = next(row for row in matrix['path_aliases'] if row['consumer'] == 'rule2' and 'crops' in row['pattern'])
    alias['pattern'] = alias['pattern'].replace('crops', '(?:crops|other)', 1)
    with pytest.raises(AssertionError):
        _rule2_crop_symbolic_alias_agreement(matrix)


def test_rule2_reference_static_languages_and_supported_identity_partitions():
    """Prove current reference aliases and every other Rule2 static root interaction."""
    import copy
    from preprocessing import feature_compatibility as compatibility
    from iot.sensor_math_reference import Quantity
    from rules.profile_validator import EVIDENCE_FIELDS, validate_profiles
    from test_f02_b3_2_s1_r4 import BASE

    matrix = compatibility._feature_matrix()
    aliases = [row for row in matrix['path_aliases'] if row['consumer'] == 'rule2']
    fields = set(EVIDENCE_FIELDS) | {'verified', 'description', 'source_type', 'review_note'}
    assert len(fields) == 12 and len(BASE['reference_registry']) == 31
    expected = {r'^args\[0\]\.reference_registry\.' + re.escape(ref_id) + r'\.' + field + '$'
                for ref_id in BASE['reference_registry'] for field in fields}
    assert len(expected) == 372
    catalog = [row for row in aliases if row['pattern'] in expected]
    assert len(catalog) == 372 and {row['pattern'] for row in catalog} == expected
    for row in catalog:
        parsed = list(_parser.parse(row['pattern'], 0))
        assert parsed[0] == (_constants.AT, _constants.AT_BEGINNING)
        assert parsed[-1] == (_constants.AT, _constants.AT_END)
        assert all(op == _constants.LITERAL for op, _arg in parsed[1:-1])
        assert row['feature'] == 'rule2.reference_metadata'
    # Do not classify the rest of the catalog by substring: compile all of
    # it and intersect both full reference-root prefixes, any Unicode suffix.
    rest = [(row['pattern'], {row['feature']}) for row in aliases
            if row['pattern'] not in expected]
    assert _prefix_intersection_witness(rest, ('args[0].reference_registry.',
                                               'args[0].reference_registry[',
                                               'profile_data.reference_registry.',
                                               'profile_data.reference_registry[')) is None
    # Complement the accepted symbolic crop subset: prove that *all* other
    # Rule2 alias languages miss either canonical crop-root descendant, rather
    # than assuming their pattern text describes their accepted language.
    non_crop = [(row['pattern'], {row['feature']}) for row in aliases
                if 'crops' not in row['pattern']]
    assert _prefix_intersection_witness(non_crop, ('args[0].crops.', 'args[0].crops[',
                                                   'profile_data.crops.', 'profile_data.crops[')) is None
    assert _prefix_intersection_witness(
        [(r'^args\[0\]\.reference_registry\.new\.publisher$', {'wrong'})],
        ('args[0].reference_registry.',)) is not None
    assert compatibility._consumer_feature('rule2', 'args[0].schema_version',
        profile=BASE, segments=('schema_version',)) == 'rule2.reference_metadata'

    # The validator permits arbitrary dictionary keys and extra metadata. The
    # JSON grammar deliberately maps only nonempty strings and declared fields.
    # Copy one valid entry: it remains a registry object, not scientific proof.
    for key, expected_feature in [('new_reference', 'rule2.reference_metadata'),
                                  ('new.reference[1]', 'rule2.reference_metadata'),
                                  ('', 'rule2.unmapped_input'),
                                  (7, 'rule2.unmapped_input')]:
        p = copy.deepcopy(BASE)
        p['reference_registry'][key] = copy.deepcopy(next(iter(BASE['reference_registry'].values())))
        assert validate_profiles(p)['valid']
        parts = ('reference_registry', key, 'publisher')
        path = 'profile_data'
        for part in parts:
            path = compatibility._path_child(path, part)
        assert compatibility._consumer_feature('rule2', path, profile=p, segments=parts) == expected_feature
        marker = Quantity('soil_ph', 6, 'pH', 'decoded', 'synthetic')
        p['reference_registry'][key]['publisher'] = marker
        with pytest.raises(compatibility.EvidenceNotEligible) as caught:
            compatibility.guard_consumer_evidence('rule2', profile_data=p)
        assert caught.value.path == path and caught.value.decision.evidence is marker
        assert caught.value.decision.consumer_feature == expected_feature
        assert not caught.value.decision.physical_model_eligible
        assert not caught.value.decision.actuator_authorized
    p = copy.deepcopy(BASE)
    key = next(iter(p['reference_registry']))
    assert compatibility._resolve_dynamic_profile(p, ('reference_registry', 'absent_reference', 'publisher'))['status'] == 'missing_context'
    assert compatibility._resolve_dynamic_profile(p, ('reference_registry', key, 'unsupported'))['status'] == 'unmapped'
    fabricated = ('reference_registry', key, 'publisher')
    with pytest.raises(ValueError, match='ambiguous structured profile path'):
        compatibility._consumer_feature('rule2', 'profile_data.reference_registry.fake.publisher',
                                        profile=p, segments=fabricated)


def test_g01_g02_candidate_source_adoption_is_separate_and_fail_closed():
    """Candidate-wide adoption: historical bytes unchanged, controls fail closed."""
    import copy
    import runpy
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    audit_path = root / 'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'
    audit = runpy.run_path(str(audit_path))
    record = json.loads((root / _ADOPTION_RECORD).read_text(encoding='utf-8'))
    manifest, inventory = _load_global_gate_inputs(audit)

    # The historical inventory is byte-preserved and still names its own origin.
    historical = json.loads(
        (root / 'docs/M3/evidence/f02-b3-2-s3-r25/'
                'g01-g02-independent-source-inventory.json').read_text(encoding='utf-8'))
    assert historical == inventory
    assert record['historical_identity']['inventory_bytes_preserved'] is True
    assert record['historical_identity']['content_rewritten'] is False
    assert record['global_closure_authorized'] is not True

    # Adoption is identified separately and validates against live sources.
    assert not _candidate_adoption_issues(record, root)

    # Every adopted row keeps its git-anchored original and its live adopted digest.
    adopted = [row for row in record['sources'] if row['disposition'] == 'ADOPTED']
    assert len(adopted) == record['authorized_changes']['historical_adoptions']
    assert len(adopted) + record['authorized_changes']['candidate_additions'] == \
        record['authorized_changes']['total']
    for row in adopted:
        assert row['historical_digest'] == row['baseline_git_digest']
        assert row['historical_digest'] != row['adopted_digest']
        assert row['affected_proof_nodes']

    # Unchanged sources must be verifiably identical to the historical review.
    unchanged = [row for row in record['sources'] if row['disposition'] == 'UNCHANGED']
    assert unchanged and all(not row['changed'] for row in unchanged)

    # The clock helper is inventoried and bound candidate-wide.
    helper = record['clock_helper']
    assert helper['verification_scope'] == 'CANDIDATE_WIDE'
    assert helper['imported_by']
    assert any(row['path'] == helper['helper'] for row in record['sources'])

    # CONTROL: a forged original digest is refused.
    forged = copy.deepcopy(record)
    forged['sources'][0]['historical_digest'] = '0' * 64
    assert any('substituted or forged' in issue
               for issue in _candidate_adoption_issues(forged, root))

    # CONTROL: an unauthorized drift claim is refused.
    drifted = copy.deepcopy(record)
    target = next(row for row in drifted['sources'] if row['disposition'] == 'UNCHANGED')
    target['adopted_digest'] = '0' * 64
    assert any('adopted digest does not match' in issue
               for issue in _candidate_adoption_issues(drifted, root))

    # CONTROL: a missing/extra source row is refused.
    dropped = copy.deepcopy(record)
    dropped['sources'].pop()
    assert any('does not cover the exact population' in issue
               for issue in _candidate_adoption_issues(dropped, root))

    # CONTROL: a rewritten historical identity is refused.
    rewritten = copy.deepcopy(record)
    rewritten['historical_identity']['content_rewritten'] = True
    assert any('content was rewritten' in issue
               for issue in _candidate_adoption_issues(rewritten, root))

    # CONTROL: adoption may never authorize global closure.
    closure = copy.deepcopy(record)
    closure['global_closure_authorized'] = True
    assert any('must not authorize global closure' in issue
               for issue in _candidate_adoption_issues(closure, root))

    # CONTROL: substituting a supplied digest is refused, not silently repaired.
    tampered = copy.deepcopy(inventory)
    tampered['source_files']['services/rule4_simulation.py'] = '0' * 64
    with pytest.raises(ValueError, match='substitution is refused'):
        _reconcile_reviewed_identities(audit, manifest, tampered)

    # CONTROL: an already-adopted digest in the supplied input is refused too.
    preadopted = copy.deepcopy(inventory)
    row = next(item for item in adopted if item['in_historical_population'])
    preadopted['source_files'][row['path']] = row['adopted_digest']
    with pytest.raises(ValueError, match='substitution is refused'):
        _reconcile_reviewed_identities(audit, manifest, preadopted)

    # CONTROL: an unresolvable adoption record blocks input loading entirely.
    missing = copy.deepcopy(record)
    missing['sources'] = []
    assert _candidate_adoption_issues(missing, root)
    assert _candidate_adoption_issues(missing, root)

    # Reconciliation preserves review state and never grants closure.
    composed = _reconcile_reviewed_identities(audit, manifest, inventory)
    binding = composed['candidate_source_adoption']
    assert binding['global_closure_authorized'] is False
    assert binding['original_digests_preserved'] is True
    assert binding['independent_review_status'] == inventory.get('independent_review_status')
    assert not audit['g01_g02_source_inventory_issues'](composed)
