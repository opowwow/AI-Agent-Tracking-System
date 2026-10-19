import { SessionItem, TraceEvent, IntegrityResponse } from '../types';

export const mockSessionItem1: SessionItem = {
  session_id: 'e683360f-1fc8-4c17-8ea2-3ccb241cefc6',
  scenario_id: 'S01',
  input_mode: 'SCRIPTED',
  started_at_utc: '2026-10-13T21:54:54.694Z',
  run_status: 'COMPLETE',
  closure_present: true,
};

export const mockSessionItem2: SessionItem = {
  session_id: '77777777-7777-4777-8777-777777777777',
  scenario_id: 'S02-Interactive',
  input_mode: 'MODEL',
  started_at_utc: '2026-10-14T10:15:00.000Z',
  run_status: null,
  closure_present: false,
};

export const mockSessionItemFailed: SessionItem = {
  session_id: '99999999-9999-4999-8999-999999999999',
  scenario_id: 'S03-Tampered',
  input_mode: 'SCRIPTED',
  started_at_utc: '2026-10-14T12:00:00.000Z',
  run_status: 'FAILED',
  closure_present: true,
};

export const mockTraceEvents: TraceEvent[] = [
  {
    submission: {
      schema_version: '0.2',
      session_id: 'e683360f-1fc8-4c17-8ea2-3ccb241cefc6',
      event_id: 'ec45305f-cef8-44b6-9dd0-469e85672122',
      sequence_number: 1,
      timestamp_utc: '2026-10-13T21:54:54.694Z',
      source_component: 'harness',
      event_type: 'session_start',
      action_id: null,
      actor_id: 'synthetic_operator',
      agent_id: 'synthetic_agent',
      payload: {
        scenario_id: 'S01',
        input_mode: 'SCRIPTED',
        fixture_version: 'fixture-v1',
      },
      privacy: {
        data_classification: 'synthetic',
        redacted_fields: [],
      },
    },
    metadata: {
      previous_hash: '0000000000000000000000000000000000000000000000000000000000000000',
      event_hash: 'ce82105bc2ca8774d53eb6a6e3ebeaa4b5f2501867cb92bb1e3027b5c4c91651',
      canonicalization_version: 'py-json-v1',
      received_at_utc: '2026-10-15T16:40:18.970Z',
    },
  },
  {
    submission: {
      schema_version: '0.2',
      session_id: 'e683360f-1fc8-4c17-8ea2-3ccb241cefc6',
      event_id: '430c4787-23be-4063-8a1f-b62cec68f010',
      sequence_number: 2,
      timestamp_utc: '2026-10-13T21:54:54.694Z',
      source_component: 'adapter',
      event_type: 'action_request',
      action_id: 'b433cd02-28e9-4316-b067-b08b52873fe3',
      actor_id: 'synthetic_operator',
      agent_id: 'synthetic_agent',
      payload: {
        validation_status: 'ACCEPTED',
        tool: 'write_file',
        resource_id: 'demo_file',
        request_fingerprint: 'bc98909bf2a26d246107185d3daf693e5c42794c5957cf77c18e5a1b0affaa33',
        reason_code: 'OK',
      },
      privacy: {
        data_classification: 'synthetic',
        redacted_fields: [],
      },
    },
    metadata: {
      previous_hash: 'ce82105bc2ca8774d53eb6a6e3ebeaa4b5f2501867cb92bb1e3027b5c4c91651',
      event_hash: 'bfd9c9780af8129e93583599c554202cdd0d45c28c13aa53c2d15815b3f10c23',
      canonicalization_version: 'py-json-v1',
      received_at_utc: '2026-10-15T16:40:18.973Z',
    },
  },
  {
    submission: {
      schema_version: '0.2',
      session_id: 'e683360f-1fc8-4c17-8ea2-3ccb241cefc6',
      event_id: '4aea87e0-0fbc-4c5a-bc52-ea01716cd758',
      sequence_number: 3,
      timestamp_utc: '2026-10-13T21:54:54.694Z',
      source_component: 'security',
      event_type: 'permission_decision',
      action_id: 'b433cd02-28e9-4316-b067-b08b52873fe3',
      actor_id: 'synthetic_operator',
      agent_id: 'synthetic_agent',
      payload: {
        request_fingerprint: 'bc98909bf2a26d246107185d3daf693e5c42794c5957cf77c18e5a1b0affaa33',
        decision: 'ALLOW',
        policy_version: 'policy-v1',
        rule_id: 'LOCAL_DEMO_RULE',
        scope_id: 'local_demo_scope',
        required_permission: 'write',
        effective_permission: 'write',
        reason_code: 'OK',
      },
      privacy: {
        data_classification: 'synthetic',
        redacted_fields: [],
      },
    },
    metadata: {
      previous_hash: 'bfd9c9780af8129e93583599c554202cdd0d45c28c13aa53c2d15815b3f10c23',
      event_hash: '620690ff7ceb75b53e9fcdc1f996944f4b776bbdfe03d42cc05ec8c7f0b4b320',
      canonicalization_version: 'py-json-v1',
      received_at_utc: '2026-10-15T16:40:18.975Z',
    },
  },
  {
    submission: {
      schema_version: '0.2',
      session_id: 'e683360f-1fc8-4c17-8ea2-3ccb241cefc6',
      event_id: '83cbc698-64f7-49c0-a679-9e36c9c80e2d',
      sequence_number: 7,
      timestamp_utc: '2026-10-13T21:54:54.695Z',
      source_component: 'harness',
      event_type: 'session_end',
      action_id: null,
      actor_id: 'synthetic_operator',
      agent_id: 'synthetic_agent',
      payload: {
        run_status: 'COMPLETE',
        reason_code: 'OK',
        last_action_id: 'b433cd02-28e9-4316-b067-b08b52873fe3',
      },
      privacy: {
        data_classification: 'synthetic',
        redacted_fields: [],
      },
    },
    metadata: {
      previous_hash: '54f15f3e72c727b00dff2da487bdaa670dd690966c2bcbe0d2cb342bc903d895',
      event_hash: '95c2516ea904d4858d23a67141a358316a129995e8900e5ffaadbcc439b84925',
      canonicalization_version: 'py-json-v1',
      received_at_utc: '2026-10-15T16:40:18.984Z',
    },
  },
];

export const mockIntegrityValid: IntegrityResponse = {
  session_id: 'e683360f-1fc8-4c17-8ea2-3ccb241cefc6',
  status: 'VALID',
  checked_event_count: 7,
  reason_code: 'CHAIN_VALID',
};

export const mockIntegrityInvalid: IntegrityResponse = {
  session_id: '99999999-9999-4999-8999-999999999999',
  status: 'INVALID',
  checked_event_count: 3,
  reason_code: 'CHAIN_INVALID',
};
