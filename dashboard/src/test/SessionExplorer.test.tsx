
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { SessionExplorer } from '../components/SessionExplorer';
import { mockSessionItem1, mockSessionItem2, mockSessionItemFailed } from './fixtures';

describe('SessionExplorer Component', () => {
  const defaultProps = {
    sessions: [mockSessionItem1, mockSessionItem2, mockSessionItemFailed],
    selectedSessionId: null,
    loading: false,
    error: null,
    onSelectSession: vi.fn(),
    onRefresh: vi.fn(),
  };

  it('renders all sessions with their scenario IDs and input modes', () => {
    render(<SessionExplorer {...defaultProps} />);

    expect(screen.getByText('S01')).toBeInTheDocument();
    expect(screen.getByText('S02-Interactive')).toBeInTheDocument();
    expect(screen.getByText('S03-Tampered')).toBeInTheDocument();

    // Check input modes
    const scriptedBadges = screen.getAllByText('SCRIPTED');
    expect(scriptedBadges.length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('MODEL')).toBeInTheDocument();
  });

  it('allows clicking a session card to trigger onSelectSession', () => {
    const onSelectMock = vi.fn();
    render(<SessionExplorer {...defaultProps} onSelectSession={onSelectMock} />);

    const sessionCard = screen.getByText('S01').closest('.cyber-card');
    expect(sessionCard).not.toBeNull();
    fireEvent.click(sessionCard!);

    expect(onSelectMock).toHaveBeenCalledWith(mockSessionItem1);
  });

  it('displays loading state correctly', () => {
    render(<SessionExplorer {...defaultProps} loading={true} sessions={[]} />);
    expect(document.querySelector('.animate-pulse')).toBeInTheDocument();
  });

  it('displays empty state when no sessions are found', () => {
    render(<SessionExplorer {...defaultProps} sessions={[]} />);
    expect(screen.getByText('No Flight Sessions Found')).toBeInTheDocument();
  });

  it('displays error state with retry button', () => {
    const onRefreshMock = vi.fn();
    render(
      <SessionExplorer
        {...defaultProps}
        error="[DATABASE_UNAVAILABLE] Could not read sessions"
        onRefresh={onRefreshMock}
      />
    );

    expect(screen.getByText('Database Connection Error')).toBeInTheDocument();
    expect(screen.getByText(/Could not read sessions/)).toBeInTheDocument();

    const retryBtn = screen.getByText('Retry');
    fireEvent.click(retryBtn);
    expect(onRefreshMock).toHaveBeenCalled();
  });

  it('filters sessions by search query', () => {
    render(<SessionExplorer {...defaultProps} />);

    const searchInput = screen.getByPlaceholderText(/Search sessions/i);
    fireEvent.change(searchInput, { target: { value: 'S02' } });

    expect(screen.getByText('S02-Interactive')).toBeInTheDocument();
    expect(screen.queryByText('S01')).not.toBeInTheDocument();
  });

  it('filters sessions by status button filter', () => {
    render(<SessionExplorer {...defaultProps} />);

    // Click COMPLETE filter
    const completeBtn = screen.getByRole('button', { name: 'COMPLETE' });
    fireEvent.click(completeBtn);

    expect(screen.getByText('S01')).toBeInTheDocument();
    expect(screen.queryByText('S02-Interactive')).not.toBeInTheDocument();
  });

  it('labels a session without closure without claiming it is active', () => {
    render(<SessionExplorer {...defaultProps} />);
    expect(screen.getByText('NO CLOSURE')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'OPEN' }));
    expect(screen.getByText('S02-Interactive')).toBeInTheDocument();
    expect(screen.queryByText('S01')).not.toBeInTheDocument();
  });
});
