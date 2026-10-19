import { describe, it, expect, vi, beforeEach } from 'vitest';
import { api } from '../api/client';
import {
  mockSessionItem1,
  mockTraceEvents,
  mockIntegrityValid,
  mockIntegrityInvalid,
} from './fixtures';

describe('API Client', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('fetches sessions list successfully', async () => {
    const mockResponse = { items: [mockSessionItem1] };
    vi.spyOn(global, 'fetch').mockResolvedValueOnce({
      ok: true,
      json: async () => mockResponse,
    } as Response);

    const sessions = await api.getSessions();
    expect(sessions).toEqual([mockSessionItem1]);
    expect(global.fetch).toHaveBeenCalledWith('http://127.0.0.1:8000/sessions');
  });

  it('fetches session events in order', async () => {
    const mockResponse = { items: mockTraceEvents };
    vi.spyOn(global, 'fetch').mockResolvedValueOnce({
      ok: true,
      json: async () => mockResponse,
    } as Response);

    const events = await api.getSessionEvents(mockSessionItem1.session_id);
    expect(events).toHaveLength(4);
    expect(events[0].submission.sequence_number).toBe(1);
    expect(global.fetch).toHaveBeenCalledWith(
      `http://127.0.0.1:8000/sessions/${mockSessionItem1.session_id}/events`
    );
  });

  it('fetches single event details by event_id', async () => {
    const mockEvent = mockTraceEvents[0];
    vi.spyOn(global, 'fetch').mockResolvedValueOnce({
      ok: true,
      json: async () => mockEvent,
    } as Response);

    const event = await api.getEvent(mockEvent.submission.event_id);
    expect(event.submission.event_id).toBe(mockEvent.submission.event_id);
    expect(event.metadata.event_hash).toBe(mockEvent.metadata.event_hash);
  });

  it('fetches VALID integrity result', async () => {
    vi.spyOn(global, 'fetch').mockResolvedValueOnce({
      ok: true,
      json: async () => mockIntegrityValid,
    } as Response);

    const integrity = await api.getSessionIntegrity(mockIntegrityValid.session_id);
    expect(integrity.status).toBe('VALID');
    expect(integrity.reason_code).toBe('CHAIN_VALID');
    expect(integrity.checked_event_count).toBe(7);
  });

  it('fetches INVALID integrity result', async () => {
    vi.spyOn(global, 'fetch').mockResolvedValueOnce({
      ok: true,
      json: async () => mockIntegrityInvalid,
    } as Response);

    const integrity = await api.getSessionIntegrity(mockIntegrityInvalid.session_id);
    expect(integrity.status).toBe('INVALID');
    expect(integrity.reason_code).toBe('CHAIN_INVALID');
    expect(integrity.checked_event_count).toBe(3);
  });

  it('handles backend 404 NOT_FOUND error correctly', async () => {
    vi.spyOn(global, 'fetch').mockResolvedValueOnce({
      ok: false,
      status: 404,
      statusText: 'Not Found',
      json: async () => ({
        error: { code: 'NOT_FOUND', message: 'Session not found' },
      }),
    } as Response);

    await expect(api.getSessionEvents('unknown-id')).rejects.toThrow('Session not found');
  });

  it('handles backend 503 DATABASE_UNAVAILABLE error correctly', async () => {
    vi.spyOn(global, 'fetch').mockResolvedValueOnce({
      ok: false,
      status: 503,
      statusText: 'Service Unavailable',
      json: async () => ({
        error: { code: 'DATABASE_UNAVAILABLE', message: 'Could not read sessions' },
      }),
    } as Response);

    await expect(api.getSessions()).rejects.toThrow('Could not read sessions');
  });

  it('handles connection network failure gracefully', async () => {
    vi.spyOn(global, 'fetch').mockRejectedValueOnce(new TypeError('Failed to fetch'));

    await expect(api.getSessions()).rejects.toThrow(
      'Unable to connect to AI Black Box backend. Ensure server is running.'
    );
  });
});
