import React, { useEffect, useState } from 'react';
import { api } from '../api/client';
import { IntegrityResponse, SessionItem } from '../types';

interface IntegrityPanelProps {
  session: SessionItem | null;
  onRefreshParent?: () => void;
}

export const IntegrityPanel: React.FC<IntegrityPanelProps> = ({
  session,
  onRefreshParent,
}) => {

  const [integrity, setIntegrity] =
    useState<IntegrityResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [refreshCount, setRefreshCount] = useState(0);

  const sessionId = session?.session_id;

  useEffect(() => {

    let cancelled = false;

    setIntegrity(null);
    setError(false);

    if (!sessionId) {
      setLoading(false);
      return;
    }

    setLoading(true);

    api.getSessionIntegrity(sessionId)
      .then(result => {
        if (!cancelled) setIntegrity(result);
      })
      .catch(() => {
        if (!cancelled) setError(true);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };

  }, [sessionId, refreshCount]);

  if (!session) {
    return (
      <div className="p-6 rounded-xl bg-cyber-900 border border-cyber-700">

        <h1 className="text-2xl font-bold">
          No session selected
        </h1>

        <p className="mt-3 text-slate-400">
          Choose an activity from the AI Sessions page first.
        </p>

      </div>
    );
  }

  const result = integrity?.session_id === sessionId
    ? integrity
    : null;

  const valid = result?.status === 'VALID';

  return (
    <div className="space-y-6">

      <div>
        <h1 className="text-3xl font-bold">
          Record Integrity
        </h1>

        <p className="text-slate-400 mt-2">
          Check the stored activity for detectable changes.
        </p>
      </div>

      <div className="p-6 rounded-xl bg-cyber-900 border border-cyber-700">

        <h2 className="text-lg font-bold">
          Selected Activity
        </h2>

        <p className="text-slate-300 mt-2">
          {session.input_mode === 'MODEL'
            ? 'Real AI request'
            : 'Scripted test'}
        </p>

        <p className="text-slate-400 mt-2">
          {new Date(session.started_at_utc).toLocaleString()}
        </p>

        <button
          type="button"
          disabled={loading}
          onClick={() => {
            setLoading(true);
            setRefreshCount(count => count + 1);
            onRefreshParent?.();
          }}
          className="mt-4 px-5 py-3 rounded-lg bg-cyan-700 text-white disabled:opacity-50"
        >
          {loading ? 'Checking Records...' : 'Check Records'}
        </button>

      </div>

      {!loading && !error && result && (
        <div className={`p-6 rounded-xl border ${
          valid
            ? 'bg-emerald-950/30 border-emerald-700'
            : 'bg-rose-950/30 border-rose-700'
        }`}>

          <h2 className={`text-2xl font-bold ${
            valid ? 'text-emerald-300' : 'text-rose-300'
          }`}>

            {valid
              ? 'Integrity Check Passed'
              : 'Integrity Check Failed'}

          </h2>

          <p className="mt-3 text-slate-200">
            {valid
              ? 'No supported integrity violations were detected in the stored records.'
              : 'The system detected an integrity problem in the stored records.'}
          </p>

          <p className="mt-4 text-3xl font-bold">
            {result.checked_event_count}
          </p>

          <p className="text-slate-300">
            Recorded events checked
          </p>

        </div>
      )}

      {error && (
        <div role="alert" className="p-5 rounded-xl border border-amber-700 bg-amber-950/30">

          <h2 className="font-bold text-amber-300">
            Integrity Unknown
          </h2>

          <p className="mt-2">
            The integrity check could not be completed.
            Try checking the records again.
          </p>

        </div>
      )}

      <div className="p-6 rounded-xl bg-cyber-900 border border-cyber-700">

        <h2 className="text-xl font-bold">
          What does this mean?
        </h2>

        <p className="mt-3 text-slate-300">
          AI Insight connects recorded events using digital
          fingerprints called hashes. If a stored event is
          changed, the integrity check can detect supported
          changes to the record.
        </p>

        <p className="mt-3 text-slate-400">
          A passing check does not prove that every AI action
          was recorded or that the AI completed its task.
          The independent verification result must be checked
          separately.
        </p>

        <details className="mt-5">

          <summary className="cursor-pointer text-cyan-400 font-semibold">
            Technical Details
          </summary>

          <div className="mt-4 space-y-3 text-slate-300">

            <p>Hash algorithm: SHA-256</p>

            <p>Canonicalization: py-json-v1</p>

            <p className="break-all">
              Session ID: {session.session_id}
            </p>

            <p>
              Initial hash: 64 zeroes.
              Each event hash includes its previous hash
              and canonical event submission.
            </p>

            <p>
              Limitations: A privileged rewrite of the entire
              chain or certain deletions at the end may not
              be detectable without a trusted external reference.
            </p>

            {result && (
              <pre className="p-4 rounded bg-cyber-950 whitespace-pre-wrap break-all">
                {JSON.stringify(result, null, 2)}
              </pre>
            )}

          </div>

        </details>

      </div>

    </div>
  );
};