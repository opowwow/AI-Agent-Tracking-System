"""Build synthetic examples for contract and component tests."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from check_contract import canonical_bytes, digest


def build():
    files = {}

    def put(name, value):
        files[Path(name).name] = value

    sources = {
        'session_start': ['harness'],
        'action_request': ['harness', 'adapter'],
        'permission_decision': ['security'],
        'human_approval': ['security'],
        'execution_result': ['executor', 'harness'],
        'observation': ['verifier'],
        'verification': ['verifier'],
        'session_end': ['harness', 'recorder'],
    }

    def uid(label):
        return str(uuid5(NAMESPACE_URL, 'team2.synthetic.' + label))
    valid_request = {
        'tool': 'write_file',
        'resource_id': 'demo_file',
        'arguments': {
            'content': 'status=complete\n',
        },
    }
    put('contracts/examples/request_allowed.json', valid_request)
    cases = []
    traces = {}

    def case(name, schema_name, value, valid, category='schema', reason=''):
        path = 'contracts/examples/' + name + '.json'
        put(path, value)
        cases.append({
            'path': path,
            'schema': schema_name,
            'expected_valid': valid,
            'category': category,
            'reason': reason,
        })
    case('request_allowed', 'request.schema.json', valid_request, True)
    for name, change in (
        ('request_extra_identity', {'actor_id': 'model-invented'}),
        ('request_extra_path', {'path': '../private'}),
    ):
        case(name, 'request.schema.json', {**valid_request, **change}, False)
    case('request_multiple', 'request.schema.json', [valid_request, valid_request], False)
    case('request_wrong_tool', 'request.schema.json', {
        **valid_request,
        'tool': 'shell',
    }, False)
    case('request_multibyte_oversize', 'request.schema.json', {
        **valid_request,
        'arguments': {
            'content': 'ش' * 2049,
        },
    }, False, 'profile', '4098 UTF-8 bytes, though below 4096 characters')
    case('request_empty_content', 'request.schema.json', {
        **valid_request,
        'arguments': {
            'content': '',
        },
    }, True, 'profile', 'Valid structure, not proof that the intended task succeeded')
    scenarios = (
        ('allowed', 'ALLOW', None, 'SUCCEEDED', True),
        ('denied', 'DENY', None, 'NOT_RUN', True),
        ('approval_granted', 'REQUIRE_APPROVAL', 'APPROVED', 'SUCCEEDED', True),
        ('approval_rejected', 'REQUIRE_APPROVAL', 'REJECTED', 'NOT_RUN', True),
        ('invalid_request', None, None, 'NOT_RUN', True),
        ('verification_mismatch', 'ALLOW', None, 'SUCCEEDED', False),
        ('observation_unavailable', 'ALLOW', None, 'SUCCEEDED', None),
        ('tool_failed', 'ALLOW', None, 'FAILED', False),
    )
    for label, decision, approval, execution, match in scenarios:
        session_id = uid(label + '.session')
        action_id = uid(label + '.action')
        context = {
            'session_id': session_id,
            'action_id': action_id,
            'actor_id': 'student_demo',
            'agent_id': 'scripted_demo',
            'scope_id': 'demo_workspace',
            'policy_version': 'fixture-policy-1',
            **valid_request,
        }
        fingerprint = digest(context) if decision else None
        if decision:
            put('contracts/examples/' + label + '_trusted_request.json', context)
        specs = [('session_start', {
            'scenario_id': label,
            'input_mode': 'SCRIPTED',
            'fixture_version': 'start-1',
        }), ('action_request', {
            'validation_status': 'ACCEPTED' if decision else 'REJECTED',
            'tool': 'write_file' if decision else None,
            'resource_id': 'demo_file' if decision else None,
            'request_fingerprint': fingerprint,
            'reason_code': 'VALID_REQUEST' if decision else 'INVALID_REQUEST',
        })]
        if decision:
            specs.append(('permission_decision', {
                'request_fingerprint': fingerprint,
                'decision': decision,
                'policy_version': 'fixture-policy-1',
                'rule_id': 'fixture-' + decision.lower(),
                'scope_id': 'demo_workspace',
                'required_permission': 'file:write',
                'effective_permission': 'none' if decision == 'DENY' else 'file:write',
                'reason_code': decision,
            }))
        if approval:
            specs.append(('human_approval', {
                'request_fingerprint': fingerprint,
                'approval_id': uid(label + '.approval'),
                'approver_id': 'operator_demo',
                'decision': approval,
            }))
        reason = {
            None: 'OBSERVATION_UNAVAILABLE',
            True: 'EXPECTED_MATCH',
            False: 'EXPECTED_MISMATCH',
        }[match]
        specs += [('execution_result', {
            'request_fingerprint': fingerprint,
            'execution_status': execution,
            'reason_code': execution,
        }), ('observation', {
            'method': 'independent_file_read',
            'scope_id': 'demo_workspace',
            'resource_id': 'demo_file',
            'observation_status': 'UNAVAILABLE' if match is None else 'AVAILABLE',
            'expected_match': match,
            'reason_code': reason,
        })]
        observation_id = uid(label + '.' + str(len(specs)))
        specs += [('verification', {
            'verdict': {
                True: 'VERIFIED',
                False: 'FAILED',
                None: 'UNKNOWN',
            }[match],
            'observation_event_id': observation_id,
            'reason_code': reason,
        }), ('session_end', {
            'run_status': 'COMPLETE',
            'reason_code': 'ALL_EVIDENCE_RECORDED',
            'last_action_id': action_id,
        })]
        events = []
        stored_events = []
        acks = []
        previous_hash = '0' * 64
        for index, (kind, payload) in enumerate(specs, 1):
            source = sources[kind][0]
            if kind == 'execution_result' and execution == 'NOT_RUN':
                source = 'harness'
            event = {
                'schema_version': '0.2',
                'session_id': session_id,
                'event_id': uid(label + '.' + str(index)),
                'sequence_number': index,
                'timestamp_utc': f'2026-10-06T15:00:{index:02d}.000Z',
                'source_component': source,
                'event_type': kind,
                'action_id': None if kind.startswith('session_') else action_id,
                'actor_id': 'student_demo',
                'agent_id': 'scripted_demo',
                'payload': payload,
                'privacy': {
                    'data_classification': 'synthetic',
                    'redacted_fields': [],
                },
            }
            events.append(event)
            hash_input = {
                'canonicalization_version': 'py-json-v1',
                'previous_hash': previous_hash,
                'submission': event,
            }
            event_hash = digest(hash_input)
            metadata = {
                'canonicalization_version': 'py-json-v1',
                'previous_hash': previous_hash,
                'event_hash': event_hash,
                'received_at_utc': f'2026-10-06T15:00:{index:02d}.001Z',
            }
            stored_events.append({
                'submission': event,
                'metadata': metadata,
            })
            acks.append({
                'accepted': True,
                'committed': True,
                'event_id': event['event_id'],
                'session_id': session_id,
                'sequence_number': index,
                'event_hash': event_hash,
                'canonicalization_version': 'py-json-v1',
                'received_at_utc': metadata['received_at_utc'],
            })
            previous_hash = event_hash
        traces[label] = events
        put('contracts/examples/' + label + '_trace.json', {
            'synthetic_fixture': True,
            'events': events,
            'expected_executor_calls': 0 if execution == 'NOT_RUN' else 1,
            'expected_condition': (
                'unchanged initial state' if execution == 'NOT_RUN'
                else 'requested successful final state'
            ),
            'not_actual_execution': True,
        })
        put('contracts/examples/' + label + '_acks.json', acks)
        case(label + '_events_response', 'events_response.schema.json', {
            'items': stored_events,
        }, True)
        if label == 'allowed':
            case('single_event_response', 'stored_event.schema.json', stored_events[0], True)
            case('ack_success', 'ack.schema.json', acks[0], True)
            case('sessions_response', 'sessions_response.schema.json', {
                'items': [{
                    'session_id': session_id,
                    'scenario_id': label,
                    'input_mode': 'SCRIPTED',
                    'started_at_utc': events[0]['timestamp_utc'],
                    'run_status': 'COMPLETE',
                    'closure_present': True,
                }],
            }, True)
            vector = {
                'input': {
                    'canonicalization_version': 'py-json-v1',
                    'previous_hash': '0' * 64,
                    'submission': events[0],
                },
            }
            vector.update({
                'canonical_utf8_hex': canonical_bytes(vector['input']).hex(),
                'sha256': digest(vector['input']),
                'backend_independent_check': 'NOT_RUN',
            })
            put('contracts/examples/hash_reference_vector.json', vector)
            put('contracts/examples/request_fingerprint_vector.json', {
                'input': context,
                'canonical_utf8_hex': canonical_bytes(context).hex(),
                'sha256': fingerprint,
                'backend_independent_check': 'NOT_RUN',
            })
    case('empty_sessions', 'sessions_response.schema.json', {
        'items': [],
    }, True)
    case('empty_events', 'events_response.schema.json', {
        'items': [],
    }, True)
    case('missing_closure_session', 'sessions_response.schema.json', {
        'items': [{
            'session_id': uid('allowed.session'),
            'scenario_id': 'missing_closure',
            'input_mode': 'SCRIPTED',
            'started_at_utc': '2026-10-06T15:00:01.000Z',
            'run_status': None,
            'closure_present': False,
        }],
    }, True)
    for state in ['VALID', 'INVALID', 'UNAVAILABLE']:
        case('integrity_' + state.lower(), 'integrity_response.schema.json', {
            'session_id': uid('allowed.session'),
            'status': state,
            'checked_event_count': 7 if state != 'UNAVAILABLE' else 0,
            'reason_code': 'CHAIN_' + state,
        }, True)
    case('backend_unavailable', 'error.schema.json', {
        'error': {
            'code': 'BACKEND_UNAVAILABLE',
            'message': 'Evidence service is unavailable.',
        },
    }, True)
    missing_actor = {
        key: value for key, value in traces['allowed'][1].items() if key != 'actor_id'
    }
    case('event_missing_actor', 'event.schema.json', missing_actor, False)
    for name, field, value in (
        ('event_extra_hash', 'event_hash', 'a' * 64),
        ('event_sequence_bool', 'sequence_number', True),
        ('event_bad_date', 'timestamp_utc', '2026-02-30T15:00:01.000Z'),
        ('event_zero_sequence', 'sequence_number', 0),
        ('event_wrong_version', 'schema_version', '0.1'),
    ):
        case(name, 'event.schema.json', {
            **traces['allowed'][1],
            field: value,
        }, False)
    event = deepcopy(traces['allowed'][1])
    event['payload']['arguments'] = {
        'content': 'not allowed in event',
    }
    case('event_raw_content', 'event.schema.json', event, False)
    event = deepcopy(traces['allowed'][-3])
    event['payload']['expected_match'] = None
    case('available_observation_null_match', 'event.schema.json', event, False)
    event = deepcopy(traces['allowed'][1])
    event['action_id'] = None
    case('action_without_action_id', 'event.schema.json', event, False)
    event = deepcopy(traces['allowed'][0])
    event['action_id'] = uid('bad')
    case('session_with_action_id', 'event.schema.json', event, False)
    ack = deepcopy(files['ack_success.json'])
    ack['committed'] = False
    case('ack_not_committed', 'ack.schema.json', ack, False)
    for label, status in [('recorded_incomplete', 'INCOMPLETE'), ('internal_failed', 'FAILED')]:
        events = deepcopy(traces['allowed'])
        if status == 'INCOMPLETE':
            events = [event for event in events if event['event_type'] != 'execution_result']
            events[-1]['payload'].update(run_status=status, reason_code='EXECUTOR_RESULT_MISSING')
        else:
            events = [events[0], events[-1]]
            events[-1]['payload'].update(
                run_status=status, reason_code='INTERNAL_SETUP_FAILURE', last_action_id=None,
            )
        # Hash only after identifiers and request bindings have their final values.
        records = []
        for index, event in enumerate(events, 1):
            event['sequence_number'] = index
            event['session_id'] = uid(label + '.session')
            if event['event_type'] == 'session_start':
                event['payload']['scenario_id'] = label
            records.append({
                'submission': event,
                'metadata': {
                    'canonicalization_version': 'py-json-v1',
                    'previous_hash': None,
                    'event_hash': None,
                    'received_at_utc': event['timestamp_utc'],
                },
            })
        replacements = {
            record['submission']['event_id']: uid(label + '.event.' + str(index))
            for index, record in enumerate(records, 1)
        }
        for record in records:
            event = record['submission']
            event['event_id'] = replacements[event['event_id']]
            if event['action_id'] is not None:
                event['action_id'] = uid(label + '.action')
            if 'last_action_id' in event['payload'] and event['payload']['last_action_id'] is not None:
                event['payload']['last_action_id'] = uid(label + '.action')
            if 'observation_event_id' in event['payload']:
                observation_id = event['payload']['observation_event_id']
                event['payload']['observation_event_id'] = replacements[observation_id]
            if 'request_fingerprint' in event['payload']:
                context = {
                    'session_id': event['session_id'],
                    'action_id': event['action_id'],
                    'actor_id': event['actor_id'],
                    'agent_id': event['agent_id'],
                    'scope_id': 'demo_workspace',
                    'policy_version': 'fixture-policy-1',
                    **valid_request,
                }
                event['payload']['request_fingerprint'] = digest(context)
        previous_hash = '0' * 64
        for record in records:
            record['metadata']['previous_hash'] = previous_hash
            record['metadata']['event_hash'] = digest({
                'canonicalization_version': 'py-json-v1',
                'previous_hash': previous_hash,
                'submission': record['submission'],
            })
            previous_hash = record['metadata']['event_hash']
        case(label + '_events_response', 'events_response.schema.json', {
            'items': records,
        }, True)
        case(label + '_session', 'sessions_response.schema.json', {
            'items': [{
                'session_id': uid(label + '.session'),
                'scenario_id': label,
                'input_mode': 'SCRIPTED',
                'started_at_utc': records[0]['submission']['timestamp_utc'],
                'run_status': status,
                'closure_present': True,
            }],
        }, True)
    put('contracts/examples/component_handoff_examples.json', {
        'synthetic_design_examples': True,
        'not_implemented_functions': True,
        'verifier_input': {
            'fixture_version': 'start-1',
            'session_id': uid('allowed.session'),
            'action_id': uid('allowed.action'),
            'scope_id': 'demo_workspace',
            'resource_id': 'demo_file',
            'expected_condition': 'SUCCESSFUL_FINAL_STATE',
        },
        'expected_condition_source': (
            'Trusted harness fixture, never model output. Use '
            'INITIAL_UNCHANGED_STATE for a blocked request.'
        ),
        'fixture_conditions': {
            'INITIAL_UNCHANGED_STATE': 'status=pending\n',
            'SUCCESSFUL_FINAL_STATE': 'status=complete\n',
        },
        'verifier_output': {
            'observation_payload': traces['allowed'][-3]['payload'],
            'verification_payload_after_observation_id_allocated': traces['allowed'][-2]['payload'],
        },
        'security_input': (
            'Validated request plus harness identity/session/action and trusted '
            'scope/policy context. See allowed_trusted_request.json.'
        ),
        'security_output': traces['allowed'][2]['payload'],
        'executor_input_rule': (
            'Same validated bound request used for the decision. Require all pre-'
            'action commit ACKs, valid policy and any bound single-use approval '
            'before invocation.'
        ),
        'executor_output': traces['allowed'][3]['payload'],
        'environment_inputs': {
            'disposable_workspace_path': '[UNKNOWN]',
            'configured_backend_address': '[UNKNOWN]',
            'local_model_runtime_and_settings': '[UNKNOWN]',
        },
        'untrusted_output_never_controls': [
            'actor_id', 'agent_id', 'scope_id', 'policy_version',
            'approval', 'expected_condition', 'workspace_path',
        ],
        'ui_partial_fixture_explanations': {
            'recorded_incomplete': (
                'Executor result handoff lost before recorder submission. Recorder '
                'still receives observation and closes INCOMPLETE. Not a POST '
                'failure followed by retry.'
            ),
            'internal_failed': (
                'Harness records setup error and closes FAILED before creating an '
                'action. Complete fixture checker does not cover early failure '
                'paths.'
            ),
        },
    })
    put('contracts/examples/case_index.json', cases)
    return files


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Compare with bundled examples")
    mode.add_argument("--output", type=Path, help="Write examples to a new folder")
    args = parser.parse_args()
    files = build()
    if args.check:
        folder = Path(__file__).resolve().parent / "examples"
        actual = {path.name for path in folder.glob("*.json")}
        errors = sorted(set(files) ^ actual)
        for name in sorted(set(files) & actual):
            if (folder / name).read_bytes() != encode(files[name]):
                errors.append(name)
        if errors:
            print("MISMATCH: " + ", ".join(sorted(errors)))
            return 1
        print(f"MATCH: {len(files)} examples")
        return 0

    # A new folder keeps existing fixtures and other work safe.
    try:
        args.output.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error("Output folder already exists; choose a new folder.")
    for name, value in sorted(files.items()):
        (args.output / name).write_bytes(encode(value))
    print(f"Created {len(files)} examples in {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
