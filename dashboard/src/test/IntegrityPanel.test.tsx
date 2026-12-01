
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { IntegrityPanel } from '../components/IntegrityPanel';
import { api } from '../api/client';
import {
  mockSessionItem1,
  mockSessionItemFailed,
  mockIntegrityValid,
  mockIntegrityInvalid,
} from './fixtures';

describe('IntegrityPanel Component', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders prompt when no session is selected', () => {
    render(<IntegrityPanel session={null} />);
    expect(screen.getByText('No Session Selected')).toBeInTheDocument();
  });

  it('fetches and displays VALID integrity state with exact backend data', async () => {
    vi.spyOn(api, 'getSessionIntegrity').mockResolvedValueOnce(mockIntegrityValid);

    render(<IntegrityPanel session={mockSessionItem1} />);

    // Shows loading initially
    expect(screen.getByText(/Auditing SHA-256 event hash chain/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText('VERIFICATION STATUS: VALID')).toBeInTheDocument();
      expect(screen.getByText('CHAIN_VALID')).toBeInTheDocument();
      expect(screen.getByText('7')).toBeInTheDocument(); // checked_event_count
      expect(screen.getByText(/All 7 stored event hashes were verified end-to-end/i)).toBeInTheDocument();
      expect(screen.getByText(/does not establish that all events were captured/i)).toBeInTheDocument();
    });

    expect(api.getSessionIntegrity).toHaveBeenCalledWith(mockSessionItem1.session_id);
  });

  it('fetches and displays INVALID integrity state with tamper detection details', async () => {
    vi.spyOn(api, 'getSessionIntegrity').mockResolvedValueOnce(mockIntegrityInvalid);

    render(<IntegrityPanel session={mockSessionItemFailed} />);

    await waitFor(() => {
      expect(screen.getByText('VERIFICATION STATUS: INVALID')).toBeInTheDocument();
      expect(screen.getByText('CHAIN_INVALID')).toBeInTheDocument();
      expect(screen.getByText('3')).toBeInTheDocument(); // failed at event 3
      expect(screen.getByText(/Integrity check failed at event #3/i)).toBeInTheDocument();
    });
  });

  it('handles backend error response gracefully without fabricating results', async () => {
    vi.spyOn(api, 'getSessionIntegrity').mockRejectedValueOnce(
      new Error('Could not check integrity')
    );

    render(<IntegrityPanel session={mockSessionItem1} />);

    await waitFor(() => {
      expect(screen.getByText('Integrity Audit Unavailable')).toBeInTheDocument();
      expect(screen.getByText(/Could not check integrity/i)).toBeInTheDocument();
    });

    // Make sure fake "VALID" or "INVALID" is not rendered
    expect(screen.queryByText('VERIFICATION STATUS: VALID')).not.toBeInTheDocument();
    expect(screen.queryByText('VERIFICATION STATUS: INVALID')).not.toBeInTheDocument();
  });

  it('allows re-triggering verification using the Verify Chain button', async () => {
    vi.spyOn(api, 'getSessionIntegrity').mockResolvedValue(mockIntegrityValid);
    const onRefreshParentMock = vi.fn();

    render(<IntegrityPanel session={mockSessionItem1} onRefreshParent={onRefreshParentMock} />);

    await waitFor(() => {
      expect(screen.getByText('VERIFICATION STATUS: VALID')).toBeInTheDocument();
    });

    const verifyBtn = screen.getByRole('button', { name: /Verify Chain/i });
    fireEvent.click(verifyBtn);

    await waitFor(() => {
      expect(api.getSessionIntegrity).toHaveBeenCalledTimes(2);
      expect(onRefreshParentMock).toHaveBeenCalled();
    });
  });
});
