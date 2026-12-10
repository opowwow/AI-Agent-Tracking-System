import {
  SessionsResponse,
  SessionItem,
  EventsResponse,
  TraceEvent,
  IntegrityResponse,
  ApiErrorResponse,
  AuthResponse,
  AuthMeResponse,
  AuthUser,
} from '../types';

export const AUTH_TOKEN_KEY = 'ai_insight_auth_token';
export const UNAUTHORIZED_EVENT = 'ai-insight:unauthorized';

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

export function getAuthToken(): string | null {
  try {
    return typeof window !== 'undefined' ? window.localStorage.getItem(AUTH_TOKEN_KEY) : null;
  } catch {
    return null;
  }
}

export function setAuthToken(token: string | null): void {
  try {
    if (typeof window === 'undefined') return;
    if (token) {
      window.localStorage.setItem(AUTH_TOKEN_KEY, token);
    } else {
      window.localStorage.removeItem(AUTH_TOKEN_KEY);
    }
  } catch {
    // Ignore storage failures
  }
}

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const token = getAuthToken();
  return {
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(extra ?? {}),
  };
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

async function handleResponse<T>(res: Response, notifyUnauthorized: boolean = true): Promise<T> {
  if (!res.ok) {
    if (res.status === 401 && notifyUnauthorized && typeof window !== 'undefined') {
      setAuthToken(null);
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
    }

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

  async login(username: string, password: string): Promise<AuthResponse> {
    try {
      const res = await fetch(`${getBaseUrl()}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      });
      const data = await handleResponse<AuthResponse>(res, false);
      setAuthToken(data.token);
      return data;
    } catch (err) {
      if (err instanceof ApiClientError) throw err;
      throw new ApiClientError(
        'Cannot connect to the authentication server. Ensure the backend is running.',
        'CONNECTION_FAILED',
        0
      );
    }
  },

  async register(username: string, password: string): Promise<AuthResponse> {
    try {
      const res = await fetch(`${getBaseUrl()}/auth/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      });
      const data = await handleResponse<AuthResponse>(res, false);
      setAuthToken(data.token);
      return data;
    } catch (err) {
      if (err instanceof ApiClientError) throw err;
      throw new ApiClientError(
        'Cannot connect to the authentication server. Ensure the backend is running.',
        'CONNECTION_FAILED',
        0
      );
    }
  },

  async getCurrentUser(): Promise<AuthUser> {
    try {
      const res = await fetch(`${getBaseUrl()}/auth/me`, {
        headers: authHeaders(),
      });
      const data = await handleResponse<AuthMeResponse>(res, false);
      return data.user;
    } catch (err) {
      if (err instanceof ApiClientError) throw err;
      throw new ApiClientError(
        'Cannot connect to the authentication server.',
        'CONNECTION_FAILED',
        0
      );
    }
  },

  async logout(): Promise<void> {
    try {
      const token = getAuthToken();
      if (token) {
        await fetch(`${getBaseUrl()}/auth/logout`, {
          method: 'POST',
          headers: authHeaders(),
        });
      }
    } catch {
      // Best-effort logout
    } finally {
      setAuthToken(null);
    }
  },

  async getSessions(): Promise<SessionItem[]> {
    try {
      const res = await fetch(`${getBaseUrl()}/sessions`, {
        headers: authHeaders(),
      });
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
      const res = await fetch(`${getBaseUrl()}/sessions/${encodeURIComponent(sessionId)}/events`, {
        headers: authHeaders(),
      });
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
      const res = await fetch(`${getBaseUrl()}/events/${encodeURIComponent(eventId)}`, {
        headers: authHeaders(),
      });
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
      const res = await fetch(`${getBaseUrl()}/sessions/${encodeURIComponent(sessionId)}/integrity`, {
        headers: authHeaders(),
      });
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
