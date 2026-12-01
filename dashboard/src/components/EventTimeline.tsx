import React from 'react';
import {
  TraceEvent,
  SessionItem,
  VerificationPayload,
} from '../types';
import {
  formatUtcTimestamp,
  getEventTypeBadge,
  getSourceBadge,
  truncateHash,
  truncateUuid,
} from '../utils/formatters';
import {
  Clock,
  ArrowRight,

  Hash,
  Terminal,
  AlertCircle,
  RefreshCw,
  ExternalLink,
  Layers,
} from 'lucide-react';

interface EventTimelineProps {
  events: TraceEvent[];
  session: SessionItem | null;
  loading: boolean;
  error: string | null;
  selectedEventId: string | null;
  onSelectEvent: (eventId: string) => void;
  onRefresh: () => void;
}

export const EventTimeline: React.FC<EventTimelineProps> = ({
  events,
  session,
  loading,
  error,
  selectedEventId,
  onSelectEvent,
  onRefresh,
}) => {
  // Ensure strict chronological ordering by sequence_number
  const sortedEvents = [...events].sort(
    (a, b) => a.submission.sequence_number - b.submission.sequence_number
  );
  const eventTypes = new Set(sortedEvents.map((event) => event.submission.event_type));
  const warnings: string[] = [];
  if (session && !loading && !error) {
    if (!session.closure_present) {
      warnings.push('No session_end recorded. The run may be in progress or may have stopped before closure; its final state is unknown.');
    } else if (!eventTypes.has('session_end')) {
      warnings.push('The session is marked closed, but its session_end event is missing from the loaded timeline.');
    }
    if (session.run_status === 'INCOMPLETE') {
      warnings.push('Stored run status: INCOMPLETE. Review which evidence was not recorded.');
    } else if (session.run_status === 'FAILED') {
      warnings.push('Stored run status: FAILED. Check the verification verdict separately.');
    } else if (session.run_status === 'COMPLETE') {
      const missing = (['execution_result', 'observation', 'verification'] as const)
        .filter((eventType) => !eventTypes.has(eventType));
      if (missing.length > 0) {
        warnings.push(`Stored run status: COMPLETE, but evidence is missing: ${missing.join(', ')}. The record does not establish the action outcome.`);
      }
    }
    const verdicts = sortedEvents
      .filter((event) => event.submission.event_type === 'verification')
      .map((event) => (event.submission.payload as VerificationPayload).verdict);
    if (verdicts.includes('FAILED')) {
      warnings.push('Verification verdict: FAILED. The observed state did not match the trusted expected state.');
    } else if (verdicts.includes('UNKNOWN')) {
      warnings.push('Verification verdict: UNKNOWN. The observed state could not be established.');
    }
  }

  return (
    <div className="space-y-4">
      {/* Timeline Controls Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 bg-cyber-900 border border-cyber-700 rounded-xl">
        <div className="flex items-center space-x-3">
          <div className="p-2 rounded-lg bg-cyber-800 border border-cyber-700">
            <Layers className="w-5 h-5 text-cyan-400" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-white tracking-wide flex items-center space-x-2">
              <span>Chronological Event Stream</span>
              <span className="text-xs px-2 py-0.5 rounded-full bg-cyber-800 text-slate-300 border border-cyber-700 font-mono">
                {sortedEvents.length} {sortedEvents.length === 1 ? 'event' : 'events'}
              </span>
            </h3>
            <p className="text-xs text-slate-400 font-mono mt-0.5">
              Flight recorder events stored and chained with SHA-256 integrity proofs
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={onRefresh}
          disabled={loading || !session}
          className="flex items-center space-x-2 px-3 py-1.5 rounded-lg bg-cyber-800 hover:bg-cyber-700 disabled:opacity-50 text-xs font-mono text-slate-300 hover:text-white border border-cyber-700 transition-colors self-start sm:self-auto"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
          <span>Refresh Events</span>
        </button>
      </div>

      {/* Error Banner */}
      {error && (
        <div className="p-4 rounded-xl bg-rose-950/40 border border-rose-800 text-rose-200 flex items-start space-x-3">
          <AlertCircle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
          <div className="flex-1">
            <h4 className="text-sm font-semibold">Failed to Retrieve Event Timeline</h4>
            <p className="text-xs font-mono mt-1 text-rose-300">{error}</p>
          </div>
          <button
            type="button"
            onClick={onRefresh}
            className="px-3 py-1 rounded bg-rose-900/60 hover:bg-rose-800 text-xs text-white"
          >
            Retry
          </button>
        </div>
      )}

      {warnings.length > 0 && (
        <div role="status" aria-live="polite" className="p-4 rounded-xl bg-amber-950/40 border border-amber-800 text-amber-100">
          <h4 className="text-sm font-semibold">Run and evidence status</h4>
          <ul className="list-disc pl-5 mt-2 space-y-1 text-xs">
            {warnings.map((warning) => <li key={warning}>{warning}</li>)}
          </ul>
        </div>
      )}

      {/* Loading Skeleton */}
      {loading && (
        <div className="space-y-3">
          {[1, 2, 3, 4].map((i) => (
            <div
              key={i}
              className="p-4 rounded-xl bg-cyber-900/70 border border-cyber-800 animate-pulse flex items-center justify-between"
            >
              <div className="flex items-center space-x-3">
                <div className="w-8 h-8 rounded bg-cyber-800" />
                <div className="space-y-2">
                  <div className="w-32 h-4 rounded bg-cyber-800" />
                  <div className="w-48 h-3 rounded bg-cyber-800" />
                </div>
              </div>
              <div className="w-24 h-6 rounded bg-cyber-800" />
            </div>
          ))}
        </div>
      )}

      {/* Empty State */}
      {!loading && !error && sortedEvents.length === 0 && (
        <div className="p-12 text-center rounded-xl bg-cyber-900/60 border border-cyber-800">
          <Terminal className="w-10 h-10 text-slate-500 mx-auto mb-3" />
          <h4 className="text-sm font-semibold text-slate-200">No Events Recorded</h4>
          <p className="text-xs text-slate-400 mt-1 max-w-sm mx-auto">
            {session
              ? 'This session has no recorded trace events in the database yet.'
              : 'Select a recording session from the explorer to view its chronological event sequence.'}
          </p>
        </div>
      )}

      {/* Events List */}
      {!loading && !error && sortedEvents.length > 0 && (
        <div className="relative border-l-2 border-cyber-700/80 ml-4 sm:ml-6 pl-4 sm:pl-6 space-y-4 py-2">
          {sortedEvents.map((item) => {
            const submission = item.submission;
            const metadata = item.metadata;
            const eventBadge = getEventTypeBadge(submission.event_type);
            const sourceBadge = getSourceBadge(submission.source_component);
            const time = formatUtcTimestamp(submission.timestamp_utc);
            const isSelected = selectedEventId === submission.event_id;
            const payload = submission.payload || {};

            return (
              <div
                key={submission.event_id}
                role="button"
                tabIndex={0}
                aria-label={`Inspect event ${submission.sequence_number}:
                ${submission.event_type}`}
                onClick={() => onSelectEvent(submission.event_id)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === '') {
                    event.preventDefault();
                    onSelectEvent(submission.event_id);
                  }
                }}
                className={`relative group p-4 rounded-xl cyber-card cursor-pointerfocus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-400 ${
                  isSelected ? 'cyber-card-active' : ''
                }`}
              >
                {/* Timeline node dot */}
                <div
                  className={`absolute -left-[25px] sm:-left-[33px] top-5 w-4 h-4 rounded-full border-2 bg-cyber-950 flex items-center justify-center transition-all ${
                    isSelected
                      ? 'border-cyan-400 bg-cyan-950 shadow-[0_0_10px_rgba(6,182,212,0.8)]'
                      : 'border-cyber-600 group-hover:border-cyan-400'
                  }`}
                >
                  <div
                    className={`w-1.5 h-1.5 rounded-full ${
                      isSelected ? 'bg-cyan-400' : 'bg-slate-500 group-hover:bg-cyan-400'
                    }`}
                  />
                </div>

                {/* Card Header */}
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs px-2 py-0.5 rounded bg-cyber-800 text-cyan-400 border border-cyber-700 font-bold">
                      #{submission.sequence_number}
                    </span>
                    <span
                      className={`cyber-badge px-2 py-0.5 rounded border text-[10px] ${eventBadge.bg} ${eventBadge.text} ${eventBadge.border}`}
                    >
                      {eventBadge.label}
                    </span>
                    <span
                      className={`text-[10px] font-mono px-2 py-0.5 rounded ${sourceBadge.bg} ${sourceBadge.text}`}
                    >
                      {sourceBadge.label}
                    </span>
                  </div>

                  <div className="flex items-center space-x-2 text-xs font-mono text-slate-400">
                    <Clock className="w-3.5 h-3.5" />
                    <span title={time.full}>{time.time}{time.ms}</span>
                    <ExternalLink className="w-3.5 h-3.5 text-slate-500 group-hover:text-cyan-400 transition-colors ml-1" />
                  </div>
                </div>

                {/* Event Summary Payload Snippet */}
                <div className="text-xs text-slate-300 font-mono bg-cyber-950/60 p-2.5 rounded-lg border border-cyber-800/80 mb-3">
                  {submission.event_type === 'session_start' && (
                    <div className="flex flex-wrap gap-x-4 gap-y-1">
                      <span>Scenario: <strong className="text-emerald-400">{payload.scenario_id}</strong></span>
                      <span>Mode: <strong className="text-cyan-400">{payload.input_mode}</strong></span>
                      <span>Fixture: <strong className="text-slate-300">{payload.fixture_version}</strong></span>
                    </div>
                  )}

                  {submission.event_type === 'action_request' && (
                    <div className="flex flex-wrap gap-x-4 gap-y-1">
                      <span>Tool: <strong className="text-cyan-300">{payload.tool ?? 'null'}</strong></span>
                      <span>Target: <strong className="text-slate-200">{payload.resource_id ?? 'null'}</strong></span>
                      <span>Validation: <strong className={payload.validation_status === 'ACCEPTED' ? 'text-emerald-400' : 'text-rose-400'}>{payload.validation_status}</strong></span>
                      <span>Reason: <span className="text-slate-400">{payload.reason_code}</span></span>
                    </div>
                  )}

                  {submission.event_type === 'permission_decision' && (
                    <div className="flex flex-wrap gap-x-4 gap-y-1">
                      <span>Decision: <strong className={payload.decision === 'ALLOW' ? 'text-emerald-400' : payload.decision === 'DENY' ? 'text-rose-400' : 'text-amber-400'}>{payload.decision}</strong></span>
                      <span>Rule: <strong className="text-violet-300">{payload.rule_id}</strong></span>
                      <span>Perm: <span className="text-slate-300">{payload.effective_permission}</span></span>
                      <span>Reason: <span className="text-slate-400">{payload.reason_code}</span></span>
                    </div>
                  )}

                  {submission.event_type === 'human_approval' && (
                    <div className="flex flex-wrap gap-x-4 gap-y-1">
                      <span>Decision: <strong className={payload.decision === 'APPROVED' ? 'text-emerald-400' : 'text-rose-400'}>{payload.decision}</strong></span>
                      <span>Approver: <strong className="text-amber-300">{payload.approver_id}</strong></span>
                    </div>
                  )}

                  {submission.event_type === 'execution_result' && (
                    <div className="flex flex-wrap gap-x-4 gap-y-1">
                      <span>Status: <strong className={payload.execution_status === 'SUCCEEDED' ? 'text-emerald-400' : 'text-rose-400'}>{payload.execution_status}</strong></span>
                      <span>Reason: <span className="text-slate-400">{payload.reason_code}</span></span>
                    </div>
                  )}

                  {submission.event_type === 'observation' && (
                    <div className="flex flex-wrap gap-x-4 gap-y-1">
                      <span>Status: <strong className="text-teal-400">{payload.observation_status}</strong></span>
                      <span>Expected Match: <strong className={payload.expected_match ? 'text-emerald-400' : 'text-rose-400'}>{String(payload.expected_match)}</strong></span>
                      <span>Scope: <span className="text-slate-400">{payload.scope_id}</span></span>
                    </div>
                  )}

                  {submission.event_type === 'verification' && (
                    <div className="flex flex-wrap gap-x-4 gap-y-1">
                      <span>Verdict: <strong className={payload.verdict === 'VERIFIED' ? 'text-emerald-400' : 'text-rose-400'}>{payload.verdict}</strong></span>
                      <span>Ref Obs: <span className="text-teal-300">{truncateUuid(payload.observation_event_id)}</span></span>
                    </div>
                  )}

                  {submission.event_type === 'session_end' && (
                    <div className="flex flex-wrap gap-x-4 gap-y-1">
                      <span>Run Status: <strong className={payload.run_status === 'COMPLETE' ? 'text-emerald-400' : 'text-rose-400'}>{payload.run_status}</strong></span>
                      <span>Reason: <span className="text-slate-400">{payload.reason_code}</span></span>
                    </div>
                  )}
                </div>

                {/* Cryptographic Linkage Footer */}
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pt-2 border-t border-cyber-800 text-[11px] font-mono text-slate-400">
                  <div className="flex items-center space-x-1.5 overflow-hidden">
                    <Hash className="w-3 h-3 text-slate-500 shrink-0" />
                    <span className="text-slate-500">Hash Link:</span>
                    <span className="text-slate-400 truncate" title={`Previous: ${metadata.previous_hash}`}>
                      {truncateHash(metadata.previous_hash, 6, 6)}
                    </span>
                    <ArrowRight className="w-3 h-3 text-cyan-400 shrink-0" />
                    <span className="text-emerald-400 font-semibold truncate" title={`Event: ${metadata.event_hash}`}>
                      {truncateHash(metadata.event_hash, 6, 6)}
                    </span>
                  </div>

                  <div className="flex items-center space-x-2 text-slate-500">
                    <span className="text-[10px]">Actor: {submission.actor_id}</span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
