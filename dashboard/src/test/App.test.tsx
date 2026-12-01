import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import { mockSessionItem2, mockIntegrityValid } from './fixtures';
import type { SessionItem } from '../types';

const calls = vi.hoisted(() => ({
  getSessions: vi.fn(),
  getSessionEvents: vi.fn(),
  getSessionIntegrity: vi.fn(),
}));

vi.mock('../api/client', () => ({
  api: calls,
  ApiClientError: class ApiClientError extends Error {},
}));

vi.mock('../components/EventTimeline', () => ({
  EventTimeline: ({ session }: { session: SessionItem | null }) => (
    <div>{!session ? 'NO_SESSION' : session.closure_present ? session.run_status : 'OPEN'}</div>
  ),
}));

describe('App session refresh', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    window.location.hash = '#timeline';
    calls.getSessionEvents.mockResolvedValue([]);
    calls.getSessionIntegrity.mockResolvedValue(mockIntegrityValid);
  });

  it('updates the selected session when the backend later records closure', async () => {
    calls.getSessions
      .mockResolvedValueOnce([mockSessionItem2])
      .mockResolvedValueOnce([{ ...mockSessionItem2, closure_present: true, run_status: 'COMPLETE' }]);

    render(<App />);
    await screen.findByText('OPEN');
    fireEvent.click(screen.getByTitle('Refresh all data'));

    await waitFor(() => {
      expect(screen.getByText('COMPLETE')).toBeInTheDocument();
      expect(screen.queryByText('OPEN')).not.toBeInTheDocument();
    });
  });

  it('warns that cached session details may be stale if the backend becomes unavailable', async () => {
    calls.getSessions.mockResolvedValueOnce([mockSessionItem2]).mockRejectedValueOnce(new Error('offline'));

    render(<App />);
    await screen.findByText('OPEN');
    fireEvent.click(screen.getByTitle('Refresh all data'));

    expect(await screen.findByRole('alert')).toHaveTextContent(/current run status is unknown/);
  });
});
