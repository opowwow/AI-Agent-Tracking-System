/**

 * Schema representations matching backend REST API models (FastAPI / SQLite)

 * and shared v0.2 contract definitions.

 */



export type SourceComponent =

    | 'harness'

    | 'adapter'

    | 'security'

    | 'executor'

    | 'verifier'

    | 'recorder';



export type EventType =

    | 'session_start'

    | 'action_request'

    | 'permission_decision'

    | 'human_approval'

    | 'execution_result'

    | 'observation'

    | 'verification'

    | 'session_end';



export type RunStatus = 'COMPLETE' | 'FAILED' | 'INCOMPLETE';



export type InputMode = 'SCRIPTED' | 'MODEL';



export interface SessionItem {

    session_id: string;

    scenario_id: string;

    input_mode: InputMode;

    started_at_utc: string;

    run_status: RunStatus | null;

    closure_present: boolean;

}



export interface SessionsResponse {

    items: SessionItem[];

}



export interface EventPrivacy {

    data_classification: 'synthetic';

    redacted_fields: string[];

}



export interface SessionStartPayload {

    scenario_id: string;

    input_mode: InputMode;

    fixture_version: string;

}



export interface ActionRequestPayload {

    validation_status: 'ACCEPTED' | 'REJECTED';

    tool: 'write_file' | null;

    resource_id: 'demo_file' | null;

    request_fingerprint: string | null;

    reason_code: string;

}



export interface PermissionDecisionPayload {

    request_fingerprint: string;

    decision: 'ALLOW' | 'DENY' | 'REQUIRE_APPROVAL';

    policy_version: string;

    rule_id: string;

    scope_id: string;

    required_permission: string;

    effective_permission: string;

    reason_code: string;

}



export interface HumanApprovalPayload {

    request_fingerprint: string;

    approval_id: string;

    approver_id: string;

    decision: 'APPROVED' | 'REJECTED';

}



export interface ExecutionResultPayload {

    request_fingerprint: string | null;

    execution_status: 'SUCCEEDED' | 'FAILED' | 'NOT_RUN';

    reason_code: string;

}



export interface ObservationPayload {

    method: 'independent_file_read';

    scope_id: string;

    resource_id: 'demo_file';

    observation_status: 'AVAILABLE' | 'UNAVAILABLE';

    expected_match: boolean | null;

    reason_code: string;

}



export interface VerificationPayload {

    verdict: 'VERIFIED' | 'FAILED' | 'UNKNOWN';

    observation_event_id: string;

    reason_code: string;

}



export interface SessionEndPayload {

    run_status: RunStatus;

    reason_code: string;

    last_action_id: string | null;

}



export type EventPayload =

    | SessionStartPayload

    | ActionRequestPayload

    | PermissionDecisionPayload

    | HumanApprovalPayload

    | ExecutionResultPayload

    | ObservationPayload

    | VerificationPayload

    | SessionEndPayload

    | Record<string, unknown>;



export interface EventSubmission {

    schema_version: '0.2';

    session_id: string;

    event_id: string;

    sequence_number: number;

    timestamp_utc: string;

    source_component: SourceComponent;

    event_type: EventType;

    action_id: string | null;

    actor_id: string;

    agent_id: string;

    payload: Record<string, any>;

    privacy: EventPrivacy;

}



export interface EventMetadata {

    previous_hash: string;

    event_hash: string;

    canonicalization_version: string;

    received_at_utc: string;

}



export interface TraceEvent {

    submission: EventSubmission;

    metadata: EventMetadata;

}



export interface EventsResponse {

    items: TraceEvent[];

}



export interface IntegrityResponse {

    session_id: string;

    status: 'VALID' | 'INVALID';

    checked_event_count: number;

    reason_code: 'CHAIN_VALID' | 'CHAIN_INVALID' | string;

}



export interface ApiErrorDetail {

    code: string;

    message: string;

}



export interface ApiErrorResponse {

    error: ApiErrorDetail;

}



export interface AuthUser {

    id: number;

    username: string;

    display_name: string;

    role: string;

}



export interface AuthResponse {

    token: string;

    user: AuthUser;

}



export interface AuthMeResponse {

    user: AuthUser;

}

