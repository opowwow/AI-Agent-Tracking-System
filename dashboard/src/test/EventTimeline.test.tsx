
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
});
