
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { EventInspector } from '../components/EventInspector';
import { api } from '../api/client';
import { mockTraceEvents } from './fixtures';

describe('EventInspector Component', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('does not render modal when eventId is null', () => {
    const { container } = render(<EventInspector eventId={null} onClose={vi.fn()} />);
    expect(container.firstChild).toBeNull();
  });

  it('fetches and displays event details when eventId is provided', async () => {
    const mockEvent = mockTraceEvents[1]; // action_request event
    vi.spyOn(api, 'getEvent').mockResolvedValueOnce(mockEvent);

    render(
      <EventInspector
        eventId={mockEvent.submission.event_id}
        onClose={vi.fn()}
      />
    );

    // Loading indicator initially
    expect(screen.getByText(/Loading event data/i)).toBeInTheDocument();

    // Wait for event data to render
    await waitFor(() => {
      expect(screen.getByText('SEQ #2')).toBeInTheDocument();
      expect(screen.getByText('Action Request')).toBeInTheDocument();
      expect(screen.getByText('write_file')).toBeInTheDocument();
      expect(screen.getByText('demo_file')).toBeInTheDocument();
      expect(screen.getByText('ACCEPTED')).toBeInTheDocument();
    });

    // Check hash metadata
    expect(screen.getByText(/Cryptographic Hash Metadata/i)).toBeInTheDocument();
    expect(screen.getByText(mockEvent.metadata.event_hash)).toBeInTheDocument();
    expect(screen.getByText(mockEvent.metadata.previous_hash)).toBeInTheDocument();
  });

  it('handles permission_decision event details correctly', async () => {
    const mockEvent = mockTraceEvents[2]; // permission_decision event
    vi.spyOn(api, 'getEvent').mockResolvedValueOnce(mockEvent);

    render(
      <EventInspector
        eventId={mockEvent.submission.event_id}
        onClose={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('ALLOW')).toBeInTheDocument();
      expect(screen.getByText('LOCAL_DEMO_RULE')).toBeInTheDocument();
      expect(screen.getByText(/Required: write/)).toBeInTheDocument();
      expect(screen.getByText(/Effective: write/)).toBeInTheDocument();
    });
  });

  it('handles session boundary events with null action_id gracefully', async () => {
    const mockStartEvent = mockTraceEvents[0]; // session_start event (action_id is null)
    vi.spyOn(api, 'getEvent').mockResolvedValueOnce(mockStartEvent);

    render(
      <EventInspector
        eventId={mockStartEvent.submission.event_id}
        onClose={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('null (Session Boundary)')).toBeInTheDocument();
      expect(screen.getByText('S01')).toBeInTheDocument();
      expect(screen.getByText('fixture-v1')).toBeInTheDocument();
    });
  });

  it('invokes onClose when clicking close button', async () => {
    const mockEvent = mockTraceEvents[0];
    vi.spyOn(api, 'getEvent').mockResolvedValueOnce(mockEvent);
    const onCloseMock = vi.fn();

    render(
      <EventInspector
        eventId={mockEvent.submission.event_id}
        onClose={onCloseMock}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('SEQ #1')).toBeInTheDocument();
    });

    const closeBtn = screen.getByRole('button', { name: 'Close' });
    fireEvent.click(closeBtn);
    expect(onCloseMock).toHaveBeenCalled();
  });

  it('displays error banner if fetching event fails', async () => {
    vi.spyOn(api, 'getEvent').mockRejectedValueOnce(new Error('Event not found'));

    render(
      <EventInspector
        eventId="invalid-uuid"
        onClose={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('Error Loading Event')).toBeInTheDocument();
      expect(screen.getByText(/Event not found/)).toBeInTheDocument();
    });
  });
});
