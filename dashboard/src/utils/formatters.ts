import { EventType, SourceComponent, RunStatus } from '../types';

export function formatUtcTimestamp(isoString: string): {
  date: string;
  time: string;
  ms: string;
  full: string;
} {
  if (!isoString) return { date: '-', time: '-', ms: '-', full: '-' };

  try {
    const d = new Date(isoString);
    if (isNaN(d.getTime())) {
      return { date: isoString, time: '', ms: '', full: isoString };
    }

    const year = d.getUTCFullYear();
    const month = String(d.getUTCMonth() + 1).padStart(2, '0');
    const day = String(d.getUTCDate()).padStart(2, '0');
    const hours = String(d.getUTCHours()).padStart(2, '0');
    const minutes = String(d.getUTCMinutes()).padStart(2, '0');
    const seconds = String(d.getUTCSeconds()).padStart(2, '0');
    const ms = String(d.getUTCMilliseconds()).padStart(3, '0');

    return {
      date: `${year}-${month}-${day}`,
      time: `${hours}:${minutes}:${seconds}`,
      ms: `.${ms}Z`,
      full: `${year}-${month}-${day} ${hours}:${minutes}:${seconds}.${ms} UTC`,
    };
  } catch {
    return { date: isoString, time: '', ms: '', full: isoString };
  }
}

export function truncateHash(hash: string, start: number = 8, end: number = 8): string {
  if (!hash) return '';
  if (hash.length <= start + end) return hash;
  return `${hash.slice(0, start)}...${hash.slice(-end)}`;
}

export function truncateUuid(uuid: string): string {
  if (!uuid) return '';
  if (uuid.length <= 12) return uuid;
  return `${uuid.slice(0, 8)}...`;
}

export function getEventTypeBadge(type: EventType): {
  label: string;
  bg: string;
  text: string;
  border: string;
  description: string;
} {
  switch (type) {
    case 'session_start':
      return {
        label: 'Session Start',
        bg: 'bg-emerald-950/60',
        text: 'text-emerald-400',
        border: 'border-emerald-800/80',
        description: 'Initialization of recorder session and flight parameters',
      };
    case 'action_request':
      return {
        label: 'Action Request',
        bg: 'bg-cyan-950/60',
        text: 'text-cyan-400',
        border: 'border-cyan-800/80',
        description: 'Agent requested tool execution with payload fingerprint',
      };
    case 'permission_decision':
      return {
        label: 'Policy Decision',
        bg: 'bg-violet-950/60',
        text: 'text-violet-400',
        border: 'border-violet-800/80',
        description: 'Security engine evaluated request against access rules',
      };
    case 'human_approval':
      return {
        label: 'Human Approval',
        bg: 'bg-amber-950/60',
        text: 'text-amber-400',
        border: 'border-amber-800/80',
        description: 'Operator intervention response on gated action',
      };
    case 'execution_result':
      return {
        label: 'Execution Result',
        bg: 'bg-indigo-950/60',
        text: 'text-indigo-400',
        border: 'border-indigo-800/80',
        description: 'Controlled executor output and completion state',
      };
    case 'observation':
      return {
        label: 'Observation',
        bg: 'bg-teal-950/60',
        text: 'text-teal-400',
        border: 'border-teal-800/80',
        description: 'Independent ground-truth probe of environment side effects',
      };
    case 'verification':
      return {
        label: 'Verification',
        bg: 'bg-blue-950/60',
        text: 'text-blue-400',
        border: 'border-blue-800/80',
        description: 'Automated assertion of execution against expectation',
      };
    case 'session_end':
      return {
        label: 'Session End',
        bg: 'bg-rose-950/60',
        text: 'text-rose-400',
        border: 'border-rose-800/80',
        description: 'Closure of flight recorder session and final run status',
      };
    default:
      return {
        label: type,
        bg: 'bg-slate-900',
        text: 'text-slate-400',
        border: 'border-slate-800',
        description: 'Uncategorized system event',
      };
  }
}

export function getSourceBadge(source: SourceComponent): {
  label: string;
  bg: string;
  text: string;
} {
  switch (source) {
    case 'harness':
      return { label: 'HARNESS', bg: 'bg-slate-800/70', text: 'text-slate-300' };
    case 'adapter':
      return { label: 'ADAPTER', bg: 'bg-cyan-900/40', text: 'text-cyan-300' };
    case 'security':
      return { label: 'SECURITY', bg: 'bg-purple-900/40', text: 'text-purple-300' };
    case 'executor':
      return { label: 'EXECUTOR', bg: 'bg-blue-900/40', text: 'text-blue-300' };
    case 'verifier':
      return { label: 'VERIFIER', bg: 'bg-teal-900/40', text: 'text-teal-300' };
    case 'recorder':
      return { label: 'RECORDER', bg: 'bg-amber-900/40', text: 'text-amber-300' };
    default:
      return { label: source, bg: 'bg-slate-800', text: 'text-slate-400' };
  }
}

export function getRunStatusBadge(status: RunStatus | null, closed: boolean): {
  label: string;
  badgeClass: string;
} {
  if (!closed) {
    return {
      label: 'ACTIVE / OPEN',
      badgeClass: 'bg-cyan-950/60 text-cyan-400 border-cyan-800',
    };
  }

  switch (status) {
    case 'COMPLETE':
      return {
        label: 'COMPLETE',
        badgeClass: 'bg-emerald-950/60 text-emerald-400 border-emerald-800',
      };
    case 'FAILED':
      return {
        label: 'FAILED',
        badgeClass: 'bg-rose-950/60 text-rose-400 border-rose-800',
      };
    case 'INCOMPLETE':
      return {
        label: 'INCOMPLETE',
        badgeClass: 'bg-amber-950/60 text-amber-400 border-amber-800',
      };
    default:
      return {
        label: 'CLOSED',
        badgeClass: 'bg-slate-900 text-slate-400 border-slate-700',
      };
  }
}
