
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { EventTimeline } from '../components/EventTimeline';
import { mockSessionItem1, mockTraceEvents } from './fixtures';

describe('EventTimeline Component', () => {
  const defaultProps = {
    events: mockTraceEvents,
    session: mockSessionItem1,
    loading: false,
    error: null,
    selectedEventId: null,
    onSelectEvent: vi.fn(),
    onRefresh: vi.fn(),
  };

  it('renders events in strict chronological order by sequence_number', () => {
    // Pass events out of order
    const shuffled = [mockTraceEvents[2], mockTraceEvents[0], mockTraceEvents[1]];
    render(<EventTimeline {...defaultProps} events={shuffled} />);

    const seqBadges = screen.getAllByText(/#\d+/);
    expect(seqBadges[0]).toHaveTextContent('#1');
    expect(seqBadges[1]).toHaveTextContent('#2');
    expect(seqBadges[2]).toHaveTextContent('#3');
  });

  it('displays event types and source component labels', () => {
    render(<EventTimeline {...defaultProps} />);

    expect(screen.getByText('Session Start')).toBeInTheDocument();
    expect(screen.getByText('Action Request')).toBeInTheDocument();
    expect(screen.getByText('Policy Decision')).toBeInTheDocument();
    expect(screen.getByText('Session End')).toBeInTheDocument();

    const harnessBadges = screen.getAllByText('HARNESS');
    expect(harnessBadges.length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('ADAPTER')).toBeInTheDocument();
    expect(screen.getByText('SECURITY')).toBeInTheDocument();
  });

  it('calls onSelectEvent when clicking an event card', () => {
    const onSelectMock = vi.fn();
    render(<EventTimeline {...defaultProps} onSelectEvent={onSelectMock} />);

    const eventCard = screen.getByText('Action Request').closest('.cyber-card');
    expect(eventCard).not.toBeNull();
    fireEvent.click(eventCard!);

    expect(onSelectMock).toHaveBeenCalledWith('430c4787-23be-4063-8a1f-b62cec68f010');
  });

  it('displays cryptographic hash linkage preview', () => {
    render(<EventTimeline {...defaultProps} />);

    const hashLinks = screen.getAllByText(/Hash Link:/i);
    expect(hashLinks.length).toBe(mockTraceEvents.length);
  });

  it('displays empty state when no events exist', () => {
    render(<EventTimeline {...defaultProps} events={[]} />);
    expect(screen.getByText('No Events Recorded')).toBeInTheDocument();
  });

  it('displays error state with retry button', () => {
    const onRefreshMock = vi.fn();
    render(
      <EventTimeline
        {...defaultProps}
        events={[]}
        error="[NOT_FOUND] Session not found"
        onRefresh={onRefreshMock}
      />
    );

    expect(screen.getByText('Failed to Retrieve Event Timeline')).toBeInTheDocument();
    expect(screen.getByText(/Session not found/)).toBeInTheDocument();

    const retryBtn = screen.getByText('Retry');
    fireEvent.click(retryBtn);
    expect(onRefreshMock).toHaveBeenCalled();
  });

  it('warns that a COMPLETE closure can still be missing action evidence', () => {
    render(<EventTimeline {...defaultProps} />);
    expect(screen.getByRole('status')).toHaveTextContent(/COMPLETE, but evidence is missing/);
    expect(screen.getByRole('status')).toHaveTextContent(/observation, verification/);
  });

  it('does not infer that a session without closure is still running', () => {
    render(<EventTimeline {...defaultProps}
      session={{ ...mockSessionItem1, closure_present: false, run_status: null }}
      events={mockTraceEvents.filter((event) => event.submission.event_type !== 'session_end')}
    />);
    expect(screen.getByRole('status')).toHaveTextContent(/No session_end recorded/);
    expect(screen.getByRole('status')).toHaveTextContent(/final state is unknown/);
  });

  it('shows run failure and verifier failure as separate findings', () => {
    const verification = {
      ...mockTraceEvents[2],
      submission: {
        ...mockTraceEvents[2].submission,
        event_id: '13e43853-d3ac-47ca-ab50-76b39f7df207',
        event_type: 'verification' as const,
        payload: { verdict: 'FAILED' },
      },
    };
    render(<EventTimeline {...defaultProps}
      session={{ ...mockSessionItem1, run_status: 'FAILED' }}
      events={[...mockTraceEvents, verification]}
    />);
    expect(screen.getByRole('status')).toHaveTextContent(/run status: FAILED/);
    expect(screen.getByRole('status')).toHaveTextContent(/Verification verdict: FAILED/);
  });

  it('shows INCOMPLETE with UNKNOWN verification without presenting the result as success', () => {
    const verification = {
      ...mockTraceEvents[2],
      submission: {
        ...mockTraceEvents[2].submission,
        event_id: '13e43853-d3ac-47ca-ab50-76b39f7df207',
        event_type: 'verification' as const,
        payload: { verdict: 'UNKNOWN' as const },
      },
    };
    render(<EventTimeline {...defaultProps}
      session={{ ...mockSessionItem1, run_status: 'INCOMPLETE' }}
      events={[...mockTraceEvents, verification]}
    />);
    expect(screen.getByRole('status')).toHaveTextContent(/run status: INCOMPLETE/);
    expect(screen.getByRole('status')).toHaveTextContent(/Verification verdict: UNKNOWN/);
  });

  it('warns when a closed session has no events available for inspection', () => {
    render(<EventTimeline {...defaultProps} events={[]} />);
    expect(screen.getByText('No Events Recorded')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent(/session_end event is missing/);
    expect(screen.getByRole('status')).toHaveTextContent(/evidence is missing/);
  });
});
