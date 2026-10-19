import React, { useEffect, useState } from 'react';
import { api, ApiClientError } from '../api/client';
import { IntegrityResponse, SessionItem } from '../types';
import {
  ShieldCheck,
  ShieldAlert,
  ShieldX,
  AlertTriangle,
  RefreshCw,
  Hash,
  Database,
  Lock,
  Layers,
  CheckCircle2,
  XCircle,
} from 'lucide-react';

interface IntegrityPanelProps {
  session: SessionItem | null;
  onRefreshParent?: () => void;
}

export const IntegrityPanel: React.FC<IntegrityPanelProps> = ({ session, onRefreshParent }) => {
  const [integrity, setIntegrity] = useState<IntegrityResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const fetchIntegrity = async () => {
    if (!session?.session_id) {
      setIntegrity(null);
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const data = await api.getSessionIntegrity(session.session_id);
      setIntegrity(data);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(`[${err.code}] ${err.message}`);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError('Failed to query integrity verification from backend.');
      }
      setIntegrity(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchIntegrity();
  }, [session?.session_id]);

  if (!session) {
    return (
      <div className="p-8 rounded-xl bg-cyber-900 border border-cyber-700 text-center">
        <Lock className="w-10 h-10 text-slate-500 mx-auto mb-3" />
        <h3 className="text-sm font-semibold text-slate-200">No Session Selected</h3>
        <p className="text-xs text-slate-400 mt-1 max-w-sm mx-auto">
          Please select a recording session from the explorer to perform cryptographic integrity verification.
        </p>
      </div>
    );
  }

  const isValid = integrity?.status === 'VALID';
  const isInvalid = integrity?.status === 'INVALID';

  return (
    <div className="space-y-6">
      {/* Top Banner and Status Indicator */}
      <div className="p-6 rounded-xl bg-cyber-900 border border-cyber-700 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center space-x-3">
            <div
              className={`p-2.5 rounded-xl border ${
                loading
                  ? 'bg-cyber-800 border-cyber-750 text-cyan-400'
                  : isValid
                  ? 'bg-emerald-950/60 border-emerald-800 text-emerald-400'
                  : isInvalid
                  ? 'bg-rose-950/60 border-rose-800 text-rose-400'
                  : 'bg-amber-950/60 border-amber-800 text-amber-400'
              }`}
            >
              {loading ? (
                <RefreshCw className="w-6 h-6 animate-spin" />
              ) : isValid ? (
                <ShieldCheck className="w-6 h-6" />
              ) : isInvalid ? (
                <ShieldX className="w-6 h-6" />
              ) : (
                <ShieldAlert className="w-6 h-6" />
              )}
            </div>

            <div>
              <div className="flex items-center space-x-2">
                <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-cyber-800 text-slate-300 border border-cyber-700">
                  Target: {session.scenario_id}
                </span>
                <span className="text-xs font-mono text-slate-400 truncate max-w-xs" title={session.session_id}>
                  {session.session_id}
                </span>
              </div>
              <h2 className="text-lg font-bold text-white tracking-wide mt-1">
                Cryptographic Flight Recorder Audit
              </h2>
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              fetchIntegrity();
              if (onRefreshParent) onRefreshParent();
            }}
            disabled={loading}
            className="flex items-center space-x-2 px-3 py-1.5 rounded-lg bg-cyber-800 hover:bg-cyber-700 disabled:opacity-50 text-xs font-mono text-slate-300 hover:text-white border border-cyber-700 transition-colors self-start sm:self-auto"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
            <span>Verify Chain</span>
          </button>
        </div>

        {/* Live Integrity Result Box */}
        {loading && (
          <div className="p-4 rounded-lg bg-cyber-950 border border-cyber-800 flex items-center space-x-3 text-xs font-mono text-slate-300">
            <RefreshCw className="w-4 h-4 text-cyan-400 animate-spin" />
            <span>Auditing SHA-256 event hash chain against backend flight ledger...</span>
          </div>
        )}

        {error && (
          <div className="p-4 rounded-lg bg-amber-950/40 border border-amber-800 text-amber-200 space-y-2">
            <div className="flex items-center space-x-2">
              <AlertTriangle className="w-4 h-4 text-amber-400" />
              <span className="font-semibold text-xs">Integrity Audit Unavailable</span>
            </div>
            <p className="text-xs font-mono text-amber-300">{error}</p>
          </div>
        )}

        {!loading && !error && integrity && (
          <div
            className={`p-5 rounded-xl border font-mono space-y-3 ${
              isValid
                ? 'bg-emerald-950/30 border-emerald-800/80 text-emerald-100'
                : 'bg-rose-950/30 border-rose-800/80 text-rose-100'
            }`}
          >
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b pb-3 border-current/20">
              <div className="flex items-center space-x-2">
                {isValid ? (
                  <CheckCircle2 className="w-5 h-5 text-emerald-400" />
                ) : (
                  <XCircle className="w-5 h-5 text-rose-400" />
                )}
                <span className="text-sm font-bold tracking-wider">
                  VERIFICATION STATUS: {integrity.status}
                </span>
              </div>

              <div className="flex items-center space-x-3 text-xs">
                <span className="opacity-80">Reason Code:</span>
                <span
                  className={`px-2 py-0.5 rounded font-bold text-xs ${
                    isValid ? 'bg-emerald-900/60 text-emerald-300' : 'bg-rose-900/60 text-rose-300'
                  }`}
                >
                  {integrity.reason_code}
                </span>
              </div>
            </div>

            <p className="text-xs leading-relaxed opacity-90">
              {isValid
                ? `All ${integrity.checked_event_count} stored event hashes were verified end-to-end by the backend. Every previous_hash matches its predecessor's event_hash, and recomputing SHA-256 over each canonicalized JSON payload matches the recorded ledger perfectly.`
                : `Integrity check failed at event #${integrity.checked_event_count}. The cryptographic chain was broken due to a sequence mismatch, payload tampering, or altered hash linkage. Reason: ${integrity.reason_code}.`}
            </p>
          </div>
        )}
      </div>

      {/* Verification Parameters Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-4 rounded-xl bg-cyber-900 border border-cyber-700 space-y-1">
          <span className="text-[10px] font-mono uppercase text-slate-400 block">Verified Events</span>
          <div className="flex items-center space-x-2">
            <Layers className="w-4 h-4 text-cyan-400" />
            <span className="text-base font-bold font-mono text-white">
              {integrity?.checked_event_count ?? (loading ? '...' : '0')}
            </span>
          </div>
          <p className="text-[10px] text-slate-500 font-mono">Sequential block items checked</p>
        </div>

        <div className="p-4 rounded-xl bg-cyber-900 border border-cyber-700 space-y-1">
          <span className="text-[10px] font-mono uppercase text-slate-400 block">Hash Engine</span>
          <div className="flex items-center space-x-2">
            <Hash className="w-4 h-4 text-emerald-400" />
            <span className="text-base font-bold font-mono text-white">SHA-256</span>
          </div>
          <p className="text-[10px] text-slate-500 font-mono">256-bit cryptographic digest</p>
        </div>

        <div className="p-4 rounded-xl bg-cyber-900 border border-cyber-700 space-y-1">
          <span className="text-[10px] font-mono uppercase text-slate-400 block">Canonicalization</span>
          <div className="flex items-center space-x-2">
            <Lock className="w-4 h-4 text-violet-400" />
            <span className="text-base font-bold font-mono text-white">py-json-v1</span>
          </div>
          <p className="text-[10px] text-slate-500 font-mono">Deterministic key sort & separators</p>
        </div>

        <div className="p-4 rounded-xl bg-cyber-900 border border-cyber-700 space-y-1">
          <span className="text-[10px] font-mono uppercase text-slate-400 block">Ledger Ground Truth</span>
          <div className="flex items-center space-x-2">
            <Database className="w-4 h-4 text-amber-400" />
            <span className="text-base font-bold font-mono text-white">FastAPI / SQLite</span>
          </div>
          <p className="text-[10px] text-slate-500 font-mono">Backend ledger verifier</p>
        </div>
      </div>

      {/* Flight Recorder Cryptographic Chain Specification */}
      <div className="p-5 rounded-xl bg-cyber-900 border border-cyber-700 space-y-4">
        <div className="flex items-center space-x-2 border-b border-cyber-750 pb-3">
          <ShieldCheck className="w-4 h-4 text-cyan-400" />
          <h3 className="text-sm font-semibold text-white tracking-wide">
            Flight Recorder Chain Verification Specification
          </h3>
        </div>

        <div className="space-y-3 text-xs font-mono text-slate-300">
          <div className="p-3 rounded-lg bg-cyber-950 border border-cyber-800 space-y-1">
            <span className="text-slate-400 text-[11px] block font-semibold">1. Genesis Hash (Initial Seed):</span>
            <p className="text-slate-400 break-all text-[11px]">
              H[0] = 0000000000000000000000000000000000000000000000000000000000000000 (64 zeroes)
            </p>
          </div>

          <div className="p-3 rounded-lg bg-cyber-950 border border-cyber-800 space-y-1">
            <span className="text-slate-400 text-[11px] block font-semibold">2. Event Hash Transition:</span>
            <p className="text-slate-300 text-[11px]">
              H[i] = SHA-256( canonical_json({'{'}"canonicalization_version": "py-json-v1", "previous_hash": H[i-1], "submission": Event[i]{'}'}) )
            </p>
          </div>

          <div className="p-3 rounded-lg bg-cyber-950 border border-cyber-800 space-y-1">
            <span className="text-slate-400 text-[11px] block font-semibold">3. Verification Guarantees:</span>
            <ul className="list-disc list-inside space-y-1 text-slate-400 text-[11px]">
              <li>Guarantees that events cannot be reordered, inserted, or omitted without invalidating subsequent hashes.</li>
              <li>Detects any post-facto modification of payloads, tools, arguments, decisions, or timestamps.</li>
              <li>Ensures that session closure state matches the presence of a terminal session_end event.</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
};
