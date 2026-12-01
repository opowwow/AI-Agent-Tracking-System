import React, { useEffect, useRef, useState } from 'react';
import {
  X,
  Shield,
  Clock,
  Terminal,
  Cpu,
  Hash,
  Lock,
  Eye,

  AlertTriangle,
  User,
  Bot,
  Copy,
  Check,
  RefreshCw,
} from 'lucide-react';
import { api, ApiClientError } from '../api/client';
import { TraceEvent } from '../types';
import {
  formatUtcTimestamp,
  getEventTypeBadge,
  getSourceBadge,
} from '../utils/formatters';
import { JsonViewer } from './JsonViewer';

interface EventInspectorProps {
  eventId: string | null;
  onClose: () => void;
  onSelectEventId?: (eventId: string) => void;
}

export const EventInspector: React.FC<EventInspectorProps> = ({
  eventId,
  onClose,
  onSelectEventId,
}) => {
  const [event, setEvent] = useState<TraceEvent | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedHash, setCopiedHash] = useState<string | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);

useEffect(() => {
  if (!eventId) return;

  const previousFocus = document.activeElement as HTMLElement | null;
  closeButtonRef.current?.focus();

  const handleKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Escape') {
      event.preventDefault();
      onClose();
    }
  };

  document.addEventListener('keydown', handleKeyDown);
  return () => {
    document.removeEventListener('keydown', handleKeyDown);
    previousFocus?.focus();
  };
}, [eventId, onClose]);

  useEffect(() => {
    if (!eventId) {
      setEvent(null);
      setError(null);
      return;
    }

    let isMounted = true;
    const fetchEvent = async () => {
      setLoading(true);
      setError(null);
      try {
        const data = await api.getEvent(eventId);
        if (isMounted) {
          setEvent(data);
        }
      } catch (err) {
        if (isMounted) {
          if (err instanceof ApiClientError) {
            setError(`[${err.code}] ${err.message}`);
          } else if (err instanceof Error) {
            setError(err.message);
          } else {
            setError('Failed to load event details.');
          }
        }
      } finally {
        if (isMounted) {
          setLoading(false);
        }
      }
    };

    fetchEvent();

    return () => {
      isMounted = false;
    };
  }, [eventId]);

  if (!eventId) return null;

  const handleCopy = (text: string, label: string) => {
    navigator.clipboard.writeText(text);
    setCopiedHash(label);
    setTimeout(() => setCopiedHash(null), 2000);
  };

  const submission = event?.submission;
  const metadata = event?.metadata;
  const payload = submission?.payload || {};
  const eventBadge = submission ? getEventTypeBadge(submission.event_type) : null;
  const sourceBadge = submission ? getSourceBadge(submission.source_component) : null;
  const timestamp = submission ? formatUtcTimestamp(submission.timestamp_utc) : null;
  const receivedAt = metadata ? formatUtcTimestamp(metadata.received_at_utc) : null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 bg-black/80 backdrop-blur-sm animate-in fade-in duration-200"
      onClick={onClose}
    >
      <div
        className="relative w-full max-w-4xl max-h-[90vh] bg-cyber-900 border border-cyber-700 rounded-xl shadow-2xl flex flex-col overflow-hidden text-slate-100"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="event-inspector-title"
      >
        {/* Top Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-cyber-700 bg-cyber-850">
          <div className="flex items-center space-x-3">
            <span className="px-2.5 py-1 rounded bg-cyber-700 text-cyan-400 font-mono text-xs font-bold border border-cyber-600">
              SEQ #{submission?.sequence_number ?? '...'}
            </span>
            {eventBadge && (
              <span
                className={`cyber-badge px-2.5 py-1 rounded border ${eventBadge.bg} ${eventBadge.text} ${eventBadge.border}`}
              >
                {eventBadge.label}
              </span>
            )}
            <h2 id="event-inspector-title" className="text-base font-semibold text-white tracking-wide">
              Event Inspector
            </h2>
          </div>

          <button
            ref={closeButtonRef}
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-cyber-700 transition-colors"
            title="Close Inspector"
            aria-label="Close"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Modal Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {loading && (
            <div className="flex flex-col items-center justify-center py-16 space-y-3">
              <RefreshCw className="w-8 h-8 text-cyan-400 animate-spin" />
              <p className="text-xs font-mono text-slate-400">Loading event data from flight recorder...</p>
            </div>
          )}

          {error && (
            <div className="p-4 rounded-lg bg-rose-950/40 border border-rose-800 text-rose-200 flex items-start space-x-3">
              <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
              <div>
                <p className="text-sm font-semibold">Error Loading Event</p>
                <p className="text-xs font-mono mt-1 text-rose-300">{error}</p>
              </div>
            </div>
          )}

          {!loading && !error && event && submission && (
            <>
              {/* Event Identifiers Grid */}
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
                <div className="p-3 rounded-lg bg-cyber-850/80 border border-cyber-750">
                  <span className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Source Component</span>
                  <div className="flex items-center space-x-1.5">
                    <Terminal className="w-3.5 h-3.5 text-cyan-400" />
                    <span className="font-mono text-xs font-semibold text-slate-200">
                      {sourceBadge?.label || submission.source_component}
                    </span>
                  </div>
                </div>

                <div className="p-3 rounded-lg bg-cyber-850/80 border border-cyber-750">
                  <span className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Actor ID</span>
                  <div className="flex items-center space-x-1.5">
                    <User className="w-3.5 h-3.5 text-slate-400" />
                    <span className="font-mono text-xs text-slate-200 truncate">{submission.actor_id}</span>
                  </div>
                </div>

                <div className="p-3 rounded-lg bg-cyber-850/80 border border-cyber-750">
                  <span className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Agent ID</span>
                  <div className="flex items-center space-x-1.5">
                    <Bot className="w-3.5 h-3.5 text-cyan-400" />
                    <span className="font-mono text-xs text-slate-200 truncate">{submission.agent_id}</span>
                  </div>
                </div>

                <div className="p-3 rounded-lg bg-cyber-850/80 border border-cyber-750">
                  <span className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Timestamp (UTC)</span>
                  <div className="flex items-center space-x-1.5">
                    <Clock className="w-3.5 h-3.5 text-slate-400" />
                    <span className="font-mono text-xs text-slate-200" title={timestamp?.full}>
                      {timestamp?.time} {timestamp?.ms}
                    </span>
                  </div>
                </div>
              </div>

              {/* Action ID and Event ID Bar */}
              <div className="p-3 rounded-lg bg-cyber-850/50 border border-cyber-800 space-y-2 text-xs font-mono">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1">
                  <span className="text-slate-400 text-[11px]">EVENT ID:</span>
                  <div className="flex items-center space-x-2">
                    <span className="text-cyan-300 select-all">{submission.event_id}</span>
                    <button
                      type="button"
                      onClick={() => handleCopy(submission.event_id, 'event_id')}
                      className="p-1 hover:bg-cyber-700 rounded text-slate-400 hover:text-white"
                      title="Copy Event ID"
                    >
                      {copiedHash === 'event_id' ? (
                        <Check className="w-3 h-3 text-emerald-400" />
                      ) : (
                        <Copy className="w-3 h-3" />
                      )}
                    </button>
                  </div>
                </div>

                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1">
                  <span className="text-slate-400 text-[11px]">ACTION ID:</span>
                  <div className="flex items-center space-x-2">
                    <span className={submission.action_id ? 'text-slate-200 select-all' : 'text-slate-500 italic'}>
                      {submission.action_id || 'null (Session Boundary)'}
                    </span>
                    {submission.action_id && (
                      <button
                        type="button"
                        onClick={() => handleCopy(submission.action_id!, 'action_id')}
                        className="p-1 hover:bg-cyber-700 rounded text-slate-400 hover:text-white"
                        title="Copy Action ID"
                      >
                        {copiedHash === 'action_id' ? (
                          <Check className="w-3 h-3 text-emerald-400" />
                        ) : (
                          <Copy className="w-3 h-3" />
                        )}
                      </button>
                    )}
                  </div>
                </div>
              </div>

              {/* Domain Specific Payload Card */}
              <div className="p-4 rounded-xl bg-cyber-850 border border-cyber-700 space-y-3">
                <div className="flex items-center justify-between border-b border-cyber-750 pb-2">
                  <div className="flex items-center space-x-2">
                    <Cpu className="w-4 h-4 text-cyan-400" />
                    <h3 className="text-sm font-semibold text-white tracking-wide">
                      Domain Payload Details — {eventBadge?.label}
                    </h3>
                  </div>
                  <span className="text-[11px] font-mono text-slate-400">
                    Schema v{submission.schema_version}
                  </span>
                </div>

                {/* Specific Event Type Renderers */}
                {submission.event_type === 'session_start' && (
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3 font-mono text-xs">
                    <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                      <span className="text-[10px] text-slate-400 block mb-1">Scenario ID</span>
                      <span className="text-emerald-400 font-semibold">{payload.scenario_id ?? 'N/A'}</span>
                    </div>
                    <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                      <span className="text-[10px] text-slate-400 block mb-1">Input Mode</span>
                      <span className="text-cyan-400 font-semibold">{payload.input_mode ?? 'N/A'}</span>
                    </div>
                    <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                      <span className="text-[10px] text-slate-400 block mb-1">Fixture Version</span>
                      <span className="text-slate-300">{payload.fixture_version ?? 'N/A'}</span>
                    </div>
                  </div>
                )}

                {submission.event_type === 'action_request' && (
                  <div className="space-y-3 font-mono text-xs">
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Validation Status</span>
                        <span
                          className={`font-semibold ${
                            payload.validation_status === 'ACCEPTED' ? 'text-emerald-400' : 'text-rose-400'
                          }`}
                        >
                          {payload.validation_status ?? 'N/A'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Target Tool</span>
                        <span className="text-cyan-300">{payload.tool ?? 'null'}</span>
                      </div>
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Resource ID</span>
                        <span className="text-slate-300">{payload.resource_id ?? 'null'}</span>
                      </div>
                    </div>

                    <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800 space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="text-[10px] text-slate-400">Request Fingerprint</span>
                        {payload.request_fingerprint && (
                          <button
                            type="button"
                            onClick={() => handleCopy(payload.request_fingerprint, 'fp')}
                            className="text-[10px] text-cyan-400 hover:underline flex items-center space-x-1"
                          >
                            <Copy className="w-2.5 h-2.5" />
                            <span>Copy</span>
                          </button>
                        )}
                      </div>
                      <p className="text-slate-200 break-all select-all font-mono text-[11px]">
                        {payload.request_fingerprint ?? 'null'}
                      </p>
                    </div>

                    <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                      <span className="text-[10px] text-slate-400 block mb-1">Reason Code</span>
                      <span className="text-slate-200">{payload.reason_code ?? 'N/A'}</span>
                    </div>
                  </div>
                )}

                {submission.event_type === 'permission_decision' && (
                  <div className="space-y-3 font-mono text-xs">
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Security Decision</span>
                        <span
                          className={`font-bold px-2 py-0.5 rounded text-xs ${
                            payload.decision === 'ALLOW'
                              ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                              : payload.decision === 'DENY'
                              ? 'bg-rose-950 text-rose-400 border border-rose-800'
                              : 'bg-amber-950 text-amber-400 border border-amber-800'
                          }`}
                        >
                          {payload.decision ?? 'N/A'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Rule ID</span>
                        <span className="text-violet-300 font-semibold">{payload.rule_id ?? 'N/A'}</span>
                      </div>
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Policy Version</span>
                        <span className="text-slate-300">{payload.policy_version ?? 'N/A'}</span>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Required vs Effective Permission</span>
                        <div className="flex items-center space-x-2 text-slate-200">
                          <span className="px-1.5 py-0.5 rounded bg-cyber-800 text-slate-300">
                            Required: {payload.required_permission ?? 'N/A'}
                          </span>
                          <span>&rarr;</span>
                          <span className="px-1.5 py-0.5 rounded bg-cyber-800 text-cyan-300">
                            Effective: {payload.effective_permission ?? 'N/A'}
                          </span>
                        </div>
                      </div>

                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Scope ID & Reason Code</span>
                        <span className="text-slate-300 block">Scope: {payload.scope_id ?? 'N/A'}</span>
                        <span className="text-slate-400 text-[11px] block">Reason: {payload.reason_code ?? 'N/A'}</span>
                      </div>
                    </div>

                    <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                      <span className="text-[10px] text-slate-400 block mb-1">Fingerprint</span>
                      <p className="text-slate-300 break-all select-all font-mono text-[11px]">
                        {payload.request_fingerprint ?? 'N/A'}
                      </p>
                    </div>
                  </div>
                )}

                {submission.event_type === 'human_approval' && (
                  <div className="space-y-3 font-mono text-xs">
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Operator Decision</span>
                        <span
                          className={`font-bold px-2 py-0.5 rounded text-xs ${
                            payload.decision === 'APPROVED'
                              ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                              : 'bg-rose-950 text-rose-400 border border-rose-800'
                          }`}
                        >
                          {payload.decision ?? 'N/A'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Approver ID</span>
                        <span className="text-amber-300 font-semibold">{payload.approver_id ?? 'N/A'}</span>
                      </div>
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Approval ID</span>
                        <span className="text-slate-300 truncate block">{payload.approval_id ?? 'N/A'}</span>
                      </div>
                    </div>
                  </div>
                )}

                {submission.event_type === 'execution_result' && (
                  <div className="space-y-3 font-mono text-xs">
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Execution Status</span>
                        <span
                          className={`font-bold px-2 py-0.5 rounded text-xs ${
                            payload.execution_status === 'SUCCEEDED'
                              ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                              : payload.execution_status === 'FAILED'
                              ? 'bg-rose-950 text-rose-400 border border-rose-800'
                              : 'bg-slate-800 text-slate-400 border border-slate-700'
                          }`}
                        >
                          {payload.execution_status ?? 'N/A'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Reason Code</span>
                        <span className="text-slate-200">{payload.reason_code ?? 'N/A'}</span>
                      </div>
                    </div>
                    {payload.request_fingerprint && (
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Fingerprint</span>
                        <p className="text-slate-300 break-all select-all font-mono text-[11px]">
                          {payload.request_fingerprint}
                        </p>
                      </div>
                    )}
                  </div>
                )}

                {submission.event_type === 'observation' && (
                  <div className="space-y-3 font-mono text-xs">
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Observation Status</span>
                        <span
                          className={`font-semibold ${
                            payload.observation_status === 'AVAILABLE' ? 'text-teal-400' : 'text-amber-400'
                          }`}
                        >
                          {payload.observation_status ?? 'N/A'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Expected Match</span>
                        <span
                          className={`font-semibold ${
                            payload.expected_match === true
                              ? 'text-emerald-400'
                              : payload.expected_match === false
                              ? 'text-rose-400'
                              : 'text-slate-500'
                          }`}
                        >
                          {payload.expected_match === null ? 'null' : String(payload.expected_match)}
                        </span>
                      </div>
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Resource / Scope</span>
                        <span className="text-slate-300 block">{payload.resource_id ?? 'N/A'}</span>
                        <span className="text-slate-500 text-[10px]">{payload.scope_id ?? 'N/A'}</span>
                      </div>
                    </div>
                    <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                      <span className="text-[10px] text-slate-400 block mb-1">Probe Method & Reason</span>
                      <span className="text-slate-300 block">Method: {payload.method ?? 'N/A'}</span>
                      <span className="text-slate-400 text-[11px] block">Reason: {payload.reason_code ?? 'N/A'}</span>
                    </div>
                  </div>
                )}

                {submission.event_type === 'verification' && (
                  <div className="space-y-3 font-mono text-xs">
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Verification Verdict</span>
                        <span
                          className={`font-bold px-2.5 py-1 rounded text-xs inline-block ${
                            payload.verdict === 'VERIFIED'
                              ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                              : payload.verdict === 'FAILED'
                              ? 'bg-rose-950 text-rose-400 border border-rose-800'
                              : 'bg-amber-950 text-amber-400 border border-amber-800'
                          }`}
                        >
                          {payload.verdict ?? 'N/A'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                        <span className="text-[10px] text-slate-400 block mb-1">Reason Code</span>
                        <span className="text-slate-200">{payload.reason_code ?? 'N/A'}</span>
                      </div>
                    </div>

                    <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                      <span className="text-[10px] text-slate-400 block mb-1">Observation Reference Event ID</span>
                      <div className="flex items-center space-x-2">
                        <span className="text-teal-300 font-mono select-all text-xs">
                          {payload.observation_event_id ?? 'N/A'}
                        </span>
                        {payload.observation_event_id && onSelectEventId && (
                          <button
                            type="button"
                            onClick={() => onSelectEventId(payload.observation_event_id)}
                            className="px-2 py-0.5 rounded bg-cyber-800 hover:bg-cyber-700 text-[10px] text-cyan-400 hover:text-white"
                          >
                            Jump to Event &rarr;
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                )}

                {submission.event_type === 'session_end' && (
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3 font-mono text-xs">
                    <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                      <span className="text-[10px] text-slate-400 block mb-1">Final Run Status</span>
                      <span
                        className={`font-bold px-2 py-0.5 rounded text-xs ${
                          payload.run_status === 'COMPLETE'
                            ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                            : payload.run_status === 'FAILED'
                            ? 'bg-rose-950 text-rose-400 border border-rose-800'
                            : 'bg-amber-950 text-amber-400 border border-amber-800'
                        }`}
                      >
                        {payload.run_status ?? 'N/A'}
                      </span>
                    </div>
                    <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                      <span className="text-[10px] text-slate-400 block mb-1">Reason Code</span>
                      <span className="text-slate-200">{payload.reason_code ?? 'N/A'}</span>
                    </div>
                    <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800">
                      <span className="text-[10px] text-slate-400 block mb-1">Last Action ID</span>
                      <span className="text-slate-300 truncate block">{payload.last_action_id ?? 'null'}</span>
                    </div>
                  </div>
                )}
              </div>

              {/* Cryptographic Hash Verification Block */}
              {metadata && (
                <div className="p-4 rounded-xl bg-cyber-850 border border-cyber-700 space-y-3 font-mono">
                  <div className="flex items-center justify-between border-b border-cyber-750 pb-2">
                    <div className="flex items-center space-x-2">
                      <Shield className="w-4 h-4 text-emerald-400" />
                      <h3 className="text-sm font-semibold text-white tracking-wide">
                        Cryptographic Hash Metadata (SHA-256)
                      </h3>
                    </div>
                    <span className="text-[10px] px-2 py-0.5 rounded bg-cyber-800 text-slate-400 border border-cyber-700">
                      Algorithm: {metadata.canonicalization_version}
                    </span>
                  </div>

                  <div className="space-y-2 text-xs">
                    <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800 space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="text-[10px] text-slate-400 flex items-center space-x-1">
                          <Lock className="w-3 h-3 text-slate-400" />
                          <span>PREVIOUS EVENT HASH (H[i-1])</span>
                        </span>
                        <button
                          type="button"
                          onClick={() => handleCopy(metadata.previous_hash, 'prev_hash')}
                          className="text-[10px] text-cyan-400 hover:underline flex items-center space-x-1"
                        >
                          {copiedHash === 'prev_hash' ? (
                            <Check className="w-2.5 h-2.5 text-emerald-400" />
                          ) : (
                            <Copy className="w-2.5 h-2.5" />
                          )}
                          <span>Copy</span>
                        </button>
                      </div>
                      <p className="text-slate-300 break-all select-all text-[11px]">{metadata.previous_hash}</p>
                    </div>

                    <div className="p-2.5 rounded bg-cyber-900 border border-cyber-800 space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="text-[10px] text-slate-400 flex items-center space-x-1">
                          <Hash className="w-3 h-3 text-emerald-400" />
                          <span>CURRENT EVENT HASH (H[i])</span>
                        </span>
                        <button
                          type="button"
                          onClick={() => handleCopy(metadata.event_hash, 'event_hash')}
                          className="text-[10px] text-cyan-400 hover:underline flex items-center space-x-1"
                        >
                          {copiedHash === 'event_hash' ? (
                            <Check className="w-2.5 h-2.5 text-emerald-400" />
                          ) : (
                            <Copy className="w-2.5 h-2.5" />
                          )}
                          <span>Copy</span>
                        </button>
                      </div>
                      <p className="text-emerald-400 font-semibold break-all select-all text-[11px]">
                        {metadata.event_hash}
                      </p>
                    </div>

                    <div className="flex items-center justify-between pt-1 text-[11px] text-slate-400">
                      <span>Server Received UTC:</span>
                      <span className="text-slate-200">{receivedAt?.full}</span>
                    </div>
                  </div>
                </div>
              )}

              {/* Privacy and Redaction Summary */}
              {submission.privacy && (
                <div className="p-3 rounded-lg bg-cyber-850/60 border border-cyber-800 flex items-center justify-between text-xs font-mono">
                  <div className="flex items-center space-x-2 text-slate-400">
                    <Eye className="w-3.5 h-3.5" />
                    <span>Data Classification:</span>
                    <span className="text-cyan-400 uppercase">{submission.privacy.data_classification}</span>
                  </div>
                  <div className="text-slate-400">
                    Redacted Fields:{' '}
                    {submission.privacy.redacted_fields.length === 0 ? (
                      <span className="text-slate-500 italic">None</span>
                    ) : (
                      <span className="text-amber-400">{submission.privacy.redacted_fields.join(', ')}</span>
                    )}
                  </div>
                </div>
              )}

              {/* Complete Raw JSON Viewer */}
              <JsonViewer data={event} title="Complete Event Object (Submission + Hash Metadata)" defaultExpanded={false} />
            </>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-cyber-700 bg-cyber-850 flex items-center justify-between text-xs">
          <span className="text-slate-400 font-mono">
            Forensics Telemetry — AI Agent Flight Recorder
          </span>
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-1.5 rounded-lg bg-cyber-700 hover:bg-cyber-600 text-white font-medium transition-colors"
          >
            Close Inspector
          </button>
        </div>
      </div>
    </div>
  );
};
