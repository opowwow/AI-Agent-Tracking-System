import React, { useState } from 'react';
import { SessionItem } from '../types';

interface SessionExplorerProps {
  sessions: SessionItem[];
  selectedSessionId: string | null;
  loading: boolean;
  error: string | null;
  onSelectSession: (session: SessionItem) => void;
  onRefresh: () => void;
}

function sessionName(scenario: string) {
  const names: Record<string, string> = {
    allowed: 'Allowed action',
    denied: 'Blocked action',
    approval_granted: 'Approval granted',
    approval_rejected: 'Approval rejected',
    model_trial: 'Real AI request',
    invalid_request: 'Invalid request',
    unknown_scenario: 'Unknown request',
  };

 return names[scenario] || scenario.replace(/_/g, ' ');
}

function sessionStatus(session: SessionItem) {
  if (!session.closure_present) {
    return 'Ending not recorded';
  }

  if (session.run_status === 'COMPLETE') {
    return 'Reported finished';
  }

  if (session.run_status === 'FAILED') {
    return 'Run failed';
  }

  if (session.run_status === 'INCOMPLETE') {
    return 'Incomplete';
  }

  return 'Outcome unknown';
}

export const SessionExplorer: React.FC<SessionExplorerProps> = ({
  sessions,
  selectedSessionId,
  loading,
  error,
  onSelectSession,
  onRefresh,
}) => {
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('ALL');
  const [source, setSource] = useState('ALL');

  const filtered = [...sessions]
    .filter(session => {
      const text = [
        sessionName(session.scenario_id),
        session.scenario_id,
        session.session_id,
        session.input_mode,
        session.input_mode === 'MODEL' ? 'Real AI' : 'Scripted test',
      ].join(' ').toLowerCase();

      if (!text.includes(search.toLowerCase())) return false;

      if (source !== 'ALL' && session.input_mode !== source) {
        return false;
      }

      if (filter === 'OPEN') return !session.closure_present;

      if (filter !== 'ALL') {
        return session.closure_present &&
          session.run_status === filter;
      }

      return true;
    })
    .sort((a, b) =>
      b.started_at_utc.localeCompare(a.started_at_utc)
    );

  return (
    <div className="space-y-6">

      <div>
        <h1 className="text-3xl font-bold text-white">
          Previous AI Activity
        </h1>

        <p className="text-slate-400 mt-2">
          Select a previous session to see what happened,
          what was approved, and how the result was checked.
        </p>
      </div>

      <div className="p-5 rounded-xl bg-cyber-900 border border-cyber-700 space-y-4">

        <label className="block text-sm text-slate-300">
          Search activity

          <input
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="Search previous activity..."
            className="block w-full mt-2 p-3 rounded-lg bg-cyber-950 border border-cyber-700 text-white"
          />
        </label>

        <div className="flex flex-wrap items-end gap-3">

          <label className="text-sm">
            Request type

            <select
              value={source}
              onChange={e => setSource(e.target.value)}
              className="block mt-2 p-3 rounded-lg bg-cyber-950 border border-cyber-700"
            >
              <option value="ALL">All requests</option>
              <option value="MODEL">Real AI</option>
              <option value="SCRIPTED">Scripted tests</option>
            </select>
          </label>

          <label className="text-sm">
            Session status

            <select
              value={filter}
              onChange={e => setFilter(e.target.value)}
              className="block mt-2 p-3 rounded-lg bg-cyber-950 border border-cyber-700"
            >
              <option value="ALL">All sessions</option>
              <option value="COMPLETE">Reported finished</option>
              <option value="OPEN">Ending not recorded</option>
              <option value="FAILED">Failed</option>
              <option value="INCOMPLETE">Incomplete</option>
            </select>
          </label>

          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            className="px-4 py-3 rounded-lg bg-cyan-700 text-white disabled:opacity-50"
          >
            Refresh Activity
          </button>

        </div>

      </div>

      {loading && <p>Loading activity...</p>}

      {error && (
        <p role="alert" className="text-red-300">
          Activity could not be loaded. Try refreshing.
        </p>
      )}

      {!loading && !error && (
        <>
          <p className="text-slate-400">
            {filtered.length} sessions found
          </p>

          {filtered.length === 0 && (
            <p>No matching activity found.</p>
          )}

          {filtered.map(session => (
            <button
              type="button"
              key={session.session_id}
              onClick={() => onSelectSession(session)}
              className={`w-full text-left p-5 rounded-xl border transition-colors ${
                selectedSessionId === session.session_id
                  ? 'border-cyan-500 bg-cyber-850'
                  : 'border-cyber-700 bg-cyber-900 hover:border-cyan-500'
              }`}
            >
              <div className="flex flex-wrap justify-between items-center gap-3">

                <div>
                  <p className="text-xs text-cyan-400">
                    {session.input_mode === 'MODEL'
                      ? 'Real AI'
                      : 'Scripted test'}
                  </p>

                  <h2 className="text-lg font-bold mt-1">
                    {sessionName(session.scenario_id)}
                  </h2>

                  <p className="text-sm text-slate-400 mt-2">
                    {new Date(session.started_at_utc).toLocaleString()}
                    {' · Local time'}
                  </p>
                </div>

                <div>
                  <p className="text-sm text-slate-300">
                    {sessionStatus(session)}
                  </p>

                  <p className="text-cyan-400 font-semibold mt-2">
                    View Activity →
                  </p>
                </div>

              </div>
            </button>
          ))}
        </>
      )}

      <p className="text-sm text-slate-400">
        A finished session does not necessarily mean
        the AI successfully completed its task.
        Open the activity to check the actual result.
      </p>

    </div>
  );
};