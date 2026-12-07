import {
  SessionsResponse,
  SessionItem,
  EventsResponse,
  TraceEvent,
  IntegrityResponse,
  ApiErrorResponse,
} from '../types';

export class ApiClientError extends Error {
  code: string;
  status: number;

  constructor(message: string, code: string = 'UNKNOWN_ERROR', status: number = 500) {
    super(message);
    this.name = 'ApiClientError';
    this.code = code;
    this.status = status;
  }
}

const getBaseUrl = (): string => {
  const envUrl = import.meta.env.VITE_API_BASE_URL;
  if (envUrl) {
    return envUrl.replace(/\/+$/, '');
  }
  if (typeof window !== 'undefined' && window.location.origin && window.location.port !== '5173' && window.location.port !== '3000') {
    return window.location.origin.replace(/\/+$/, '');
  }
  return 'http://127.0.0.1:8000';
};

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let errorDetail: ApiErrorResponse | null = null;
    try {
      errorDetail = await res.json();
    } catch {
      // Body wasn't JSON
    }

    if (errorDetail?.error) {
      throw new ApiClientError(
        errorDetail.error.message || `Request failed with status ${res.status}`,
        errorDetail.error.code || 'REQUEST_FAILED',
        res.status
      );
    }

    throw new ApiClientError(
      `HTTP Error ${res.status}: ${res.statusText || 'Request failed'}`,
      `HTTP_${res.status}`,
      res.status
    );
  }

  return res.json() as Promise<T>;
}

export const api = {
  getBaseUrl,

  async getSessions(): Promise<SessionItem[]> {
    try {
      const res = await fetch(`${getBaseUrl()}/sessions`);
      const data = await handleResponse<SessionsResponse>(res);
      return data.items || [];
    } catch (err) {
      if (err instanceof ApiClientError) throw err;
      throw new ApiClientError(
        'Unable to connect to AI Black Box backend. Ensure server is running.',
        'CONNECTION_FAILED',
        0
      );
    }
  },

  async getSessionEvents(sessionId: string): Promise<TraceEvent[]> {
    try {
      const res = await fetch(`${getBaseUrl()}/sessions/${encodeURIComponent(sessionId)}/events`);
      const data = await handleResponse<EventsResponse>(res);
      return data.items || [];
    } catch (err) {
      if (err instanceof ApiClientError) throw err;
      throw new ApiClientError(
        `Failed to fetch events for session ${sessionId}`,
        'CONNECTION_FAILED',
        0
      );
    }
  },

  async getEvent(eventId: string): Promise<TraceEvent> {
    try {
      const res = await fetch(`${getBaseUrl()}/events/${encodeURIComponent(eventId)}`);
      return await handleResponse<TraceEvent>(res);
    } catch (err) {
      if (err instanceof ApiClientError) throw err;
      throw new ApiClientError(
        `Failed to fetch event ${eventId}`,
        'CONNECTION_FAILED',
        0
      );
    }
  },

  async getSessionIntegrity(sessionId: string): Promise<IntegrityResponse> {
    try {
      const res = await fetch(`${getBaseUrl()}/sessions/${encodeURIComponent(sessionId)}/integrity`);
      return await handleResponse<IntegrityResponse>(res);
    } catch (err) {
      if (err instanceof ApiClientError) throw err;
      throw new ApiClientError(
        `Failed to verify integrity for session ${sessionId}`,
        'CONNECTION_FAILED',
        0
      );
    }
  },
};
