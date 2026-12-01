import React from 'react';
import { TraceEvent, SessionItem } from '../types';

interface EventTimelineProps {
  events: TraceEvent[];
  session: SessionItem | null;
  loading: boolean;
  error: string | null;
  selectedEventId: string | null;
  onSelectEvent: (eventId: string) => void;
  onRefresh: () => void;
}

function explainEvent(event: TraceEvent) {
  const type = event.submission.event_type;
  const data = event.submission.payload;

  switch (type) {
    case 'session_start':
      return {
        title: 'Session started',
        description: 'The system began recording this activity.',
      };

    case 'action_request':
      return {
        title: 'Action requested',
        description: data.validation_status === 'ACCEPTED'
          ? 'The requested action passed initial validation.'
          : 'The requested action did not pass validation.',
      };

    case 'permission_decision':
      return {
        title: 'Security checked the action',
        description:
          data.decision === 'ALLOW'
            ? 'Security allowed the requested action.'
            : data.decision === 'DENY'
              ? 'Security blocked the requested action.'
              : data.decision === 'REQUIRE_APPROVAL'
                ? 'Human permission was required.'
                : 'The security decision is unknown.',
      };

    case 'human_approval':
      return {
        title: 'Human decision recorded',
        description:
          data.decision === 'APPROVED'
            ? 'The requested action was approved.'
            : data.decision === 'REJECTED'
              ? 'The requested action was rejected.'
              : 'The approval decision is unknown.',
      };

    case 'execution_result':
      return {
        title: 'Action outcome',
        description:
          data.execution_status === 'SUCCEEDED'
            ? 'The system reported that the action completed.'
            : data.execution_status === 'NOT_RUN'
              ? 'The requested action was not performed.'
              : data.execution_status === 'FAILED'
                ? 'The attempted action failed.'
                : 'The action outcome is unknown.',
      };

    case 'observation':
      return {
        title: 'Result independently inspected',
        description:
          data.observation_status === 'AVAILABLE'
            ? data.expected_match === true
              ? 'The actual file matched the expected state.'
              : data.expected_match === false
                ? 'The actual file did not match the expected state.'
                : 'The match could not be determined.'
            : 'The actual file state could not be inspected.',
      };

    case 'verification':
      return {
        title: 'Verification completed',
        description:
          data.verdict === 'VERIFIED'
            ? 'The expected result was independently confirmed.'
            : data.verdict === 'FAILED'
              ? 'The expected result did not match.'
              : 'The result could not be confirmed.',
      };

    case 'session_end':
      return {
        title: 'Session ended',
        description:
          'The ending was recorded with status: ' +
          data.run_status,
      };

    default:
      return {
        title: String(type).replace(/_/g, ' '),
        description: 'Additional recorded activity.',
      };
  }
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

  const sortedEvents = events
    .filter(event =>
      event.submission.session_id === session?.session_id
    )
    .sort((a, b) =>
      a.submission.sequence_number -
      b.submission.sequence_number
    );

  const eventTypes = new Set(
    sortedEvents.map(event => event.submission.event_type)
  );

  const warnings: string[] = [];

  if (session && !loading && !error) {

    if (!session.closure_present || !eventTypes.has('session_end')) {
      warnings.push(
        'The session ending is missing. Its final outcome may be unknown.'
      );
    }

    if (session.run_status === 'FAILED') {
      warnings.push('The session reported a failure.');
    }

    if (session.run_status === 'INCOMPLETE') {
      warnings.push('The session reported incomplete evidence.');
    }

    if (
      !eventTypes.has('execution_result') ||
      !eventTypes.has('observation') ||
      !eventTypes.has('verification')
    ) {
      warnings.push(
        'Important evidence is missing. Do not assume the action succeeded.'
      );
    }

    for (const event of sortedEvents) {
      if (event.submission.event_type === 'verification') {
        const verdict = event.submission.payload.verdict;

        if (verdict === 'FAILED') {
          warnings.push('Independent verification failed.');
        }

        if (verdict === 'UNKNOWN') {
          warnings.push('Independent verification was inconclusive.');
        }
      }
    }
  }

  return (
    <div className="space-y-6">

      <div className="flex flex-wrap justify-between items-center gap-4">

        <div>
          <h1 className="text-3xl font-bold">
            What Happened?
          </h1>

          <p className="text-slate-400 mt-2">
            Follow the recorded activity from beginning to end.
          </p>
        </div>

        <button
          type="button"
          onClick={onRefresh}
          disabled={loading || !session}
          className="px-4 py-3 rounded-lg bg-cyan-700 text-white disabled:opacity-50"
        >
          Refresh Activity
        </button>

      </div>

      {!session && (
        <p>Select a session from the AI Sessions page first.</p>
      )}

      {loading && <p>Loading recorded activity...</p>}

      {error && (
        <p role="alert" className="text-red-300">
          The activity could not be loaded.
          Its outcome is currently unknown.
        </p>
      )}

      {session && !loading && !error && (
        <>
          <div className="p-5 rounded-xl bg-cyber-900 border border-cyber-700">

            <h2 className="text-xl font-bold">
              {session.input_mode === 'MODEL'
                ? 'Real AI Activity'
                : 'Scripted Test Activity'}
            </h2>

            <p className="text-slate-400 mt-2">
              {sortedEvents.length} recorded events
            </p>

            <details className="mt-3">
              <summary className="cursor-pointer text-cyan-400">
                Session details
              </summary>

              <p className="mt-2 break-all">
                Session ID: {session.session_id}
              </p>

              <p>Scenario: {session.scenario_id}</p>
            </details>

          </div>

          {warnings.length > 0 && (
            <div role="alert" className="p-5 rounded-xl border border-amber-700 bg-amber-950/30">

              <h2 className="font-bold text-amber-300">
                Important information
              </h2>

              <ul className="list-disc pl-5 mt-2 space-y-2">
                {warnings.map((warning, index) => (
                  <li key={index}>{warning}</li>
                ))}
              </ul>

            </div>
          )}

          {sortedEvents.map(event => {
            const explanation = explainEvent(event);
            const submission = event.submission;

            return (
              <div
                key={submission.event_id}
                className="p-5 rounded-xl bg-cyber-900 border border-cyber-700"
              >
                <div className="flex items-start gap-4">

                  <div className="w-9 h-9 shrink-0 rounded-full bg-cyan-950 border border-cyan-700 flex items-center justify-center text-cyan-300 font-bold">
                    {submission.sequence_number}
                  </div>

                  <div className="flex-1 min-w-0">

                    <h2 className="text-lg font-bold">
                      {explanation.title}
                    </h2>

                    <p className="text-slate-300 mt-2">
                      {explanation.description}
                    </p>

                    <p className="text-sm text-slate-400 mt-2">
                      {new Date(submission.timestamp_utc).toLocaleTimeString()}
                    </p>

                    <details className="mt-3">

                      <summary className="cursor-pointer text-cyan-400">
                        Technical details
                      </summary>

                      <pre className="mt-3 p-3 rounded bg-cyber-950 text-sm whitespace-pre-wrap break-all">
                        {JSON.stringify(event, null, 2)}
                      </pre>

                      <button
                        type="button"
                        onClick={() => onSelectEvent(submission.event_id)}
                        className="mt-3 px-4 py-2 rounded-lg bg-cyber-800 text-cyan-300"
                      >
                        {selectedEventId === submission.event_id
                          ? 'Event selected'
                          : 'Open detailed evidence'}
                      </button>

                    </details>

                  </div>

                </div>
              </div>
            );
          })}

          {sortedEvents.length === 0 && (
            <p>No recorded events are available.</p>
          )}

        </>
      )}

    </div>
  );
};