import React, { useState } from 'react';
import { SessionItem } from '../types';
import { formatUtcTimestamp, getRunStatusBadge } from '../utils/formatters';
import {
  Search,
  AlertTriangle,
  Clock,
  RefreshCw,
  FolderOpen,
  ChevronRight,
} from 'lucide-react';

interface SessionExplorerProps {
  sessions: SessionItem[];
  selectedSessionId: string | null;
  loading: boolean;
  error: string | null;
  onSelectSession: (session: SessionItem) => void;
  onRefresh: () => void;
}

export const SessionExplorer: React.FC<SessionExplorerProps> = ({
  sessions,
  selectedSessionId,
  loading,
  error,
  onSelectSession,
  onRefresh,
}) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [filterMode, setFilterMode] = useState<'ALL' | 'COMPLETE' | 'OPEN' | 'FAILED'>('ALL');

  // Filter & Search logic
  const filteredSessions = sessions.filter((session) => {
    const matchesSearch =
      session.scenario_id.toLowerCase().includes(searchQuery.toLowerCase()) ||
      session.session_id.toLowerCase().includes(searchQuery.toLowerCase()) ||
      session.input_mode.toLowerCase().includes(searchQuery.toLowerCase());

    if (!matchesSearch) return false;

    if (filterMode === 'COMPLETE') return session.run_status === 'COMPLETE';
    if (filterMode === 'OPEN') return !session.closure_present;
    if (filterMode === 'FAILED') return session.run_status === 'FAILED';

    return true;
  });

  return (
    <div className="space-y-4">
      {/* Search & Filter Header Bar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 p-4 bg-cyber-900 border border-cyber-700 rounded-xl">
        <div className="flex-1 relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search sessions by scenario ID, UUID, or input mode..."
            className="w-full pl-9 pr-4 py-2 bg-cyber-950 border border-cyber-700 rounded-lg text-xs font-mono text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-400 focus:ring-1 focus:ring-cyan-400"
          />
        </div>

        <div className="flex items-center space-x-2">
          {/* Quick Filter Buttons */}
          <div className="flex items-center rounded-lg bg-cyber-950 p-1 border border-cyber-700 text-xs font-mono">
            {(['ALL', 'COMPLETE', 'OPEN', 'FAILED'] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setFilterMode(mode)}
                className={`px-2.5 py-1 rounded text-[11px] font-medium transition-colors ${
                  filterMode === mode
                    ? 'bg-cyber-700 text-cyan-300 shadow'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {mode}
              </button>
            ))}
          </div>

          {/* Refresh Action */}
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            className="flex items-center space-x-1.5 px-3 py-2 rounded-lg bg-cyber-800 hover:bg-cyber-700 disabled:opacity-50 text-xs font-mono text-slate-300 hover:text-white border border-cyber-700 transition-colors"
            title="Refresh sessions from database"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
            <span className="hidden sm:inline">Refresh</span>
          </button>
        </div>
      </div>

      {/* Error Feedback */}
      {error && (
        <div className="p-4 rounded-xl bg-rose-950/40 border border-rose-800 text-rose-200 flex items-start justify-between space-x-3">
          <div className="flex items-start space-x-3">
            <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
            <div>
              <h4 className="text-sm font-semibold">Database Connection Error</h4>
              <p className="text-xs font-mono mt-1 text-rose-300">{error}</p>
            </div>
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

      {/* Loading Skeletons */}
      {loading && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {[1, 2, 3].map((i) => (
            <div
              key={i}
              className="p-4 rounded-xl bg-cyber-900/60 border border-cyber-800 animate-pulse space-y-3"
            >
              <div className="flex justify-between items-center">
                <div className="w-24 h-4 bg-cyber-800 rounded" />
                <div className="w-16 h-4 bg-cyber-800 rounded" />
              </div>
              <div className="w-40 h-5 bg-cyber-800 rounded" />
              <div className="w-full h-3 bg-cyber-800 rounded" />
            </div>
          ))}
        </div>
      )}

      {/* Empty State */}
      {!loading && !error && filteredSessions.length === 0 && (
        <div className="p-12 text-center rounded-xl bg-cyber-900/60 border border-cyber-800">
          <FolderOpen className="w-10 h-10 text-slate-500 mx-auto mb-3" />
          <h4 className="text-sm font-semibold text-slate-200">
            {sessions.length === 0 ? 'No Flight Sessions Found' : 'No Matching Sessions'}
          </h4>
          <p className="text-xs text-slate-400 mt-1 max-w-sm mx-auto">
            {sessions.length === 0
              ? 'The SQLite database has no recorded sessions yet. You can run the database seed script or execute a recorded test session.'
              : 'Try clearing your search query or switching filters to see other recorded sessions.'}
          </p>
        </div>
      )}

      {/* Session Cards Grid */}
      {!loading && !error && filteredSessions.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filteredSessions.map((session) => {
            const isSelected = selectedSessionId === session.session_id;
            const statusBadge = getRunStatusBadge(session.run_status, session.closure_present);
            const time = formatUtcTimestamp(session.started_at_utc);

            return (
              <div
                key={session.session_id}
                role="button"
                tabIndex={0}
                aria-label={`Select session ${session.scenario_id},
                ${session.session_id}`}
                onClick={() => onSelectSession(session)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === '') {
                    event.preventDefault();
                    onSelectSession(session);
                  }
                }}
                className={`p-4 rounded-xl cyber-card cursor-pointer flex flex-col justify-between focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-400 ${
                  isSelected ? 'cyber-card-active' : ''
                }`}
              >
                <div>
                  {/* Top Row: Scenario and Status */}
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-mono font-semibold px-2 py-0.5 rounded bg-cyber-800 text-cyan-400 border border-cyber-700">
                      {session.input_mode}
                    </span>
                    <span
                      className={`text-[10px] font-mono px-2 py-0.5 rounded border uppercase font-semibold ${statusBadge.badgeClass}`}
                    >
                      {statusBadge.label}
                    </span>
                  </div>

                  {/* Scenario Title */}
                  <h4 className="text-sm font-bold text-white tracking-wide mb-1 flex items-center space-x-1.5">
                    <span>Scenario:</span>
                    <span className="text-cyan-300 font-mono">{session.scenario_id}</span>
                  </h4>

                  {/* Session UUID */}
                  <p className="text-[11px] font-mono text-slate-400 mb-3 truncate" title={session.session_id}>
                    ID: {session.session_id}
                  </p>
                </div>

                {/* Bottom Row: Timestamp & Select Prompt */}
                <div className="pt-3 border-t border-cyber-800 flex items-center justify-between text-xs font-mono text-slate-400">
                  <div className="flex items-center space-x-1.5" title={time.full}>
                    <Clock className="w-3.5 h-3.5 text-slate-500" />
                    <span>{time.date} {time.time}</span>
                  </div>

                  <div className="flex items-center space-x-1 text-cyan-400 font-medium group">
                    <span className="text-[11px]">{isSelected ? 'Active' : 'Select'}</span>
                    <ChevronRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" />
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
