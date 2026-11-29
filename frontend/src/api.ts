import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios';
import type {
  DocumentDetail,
  DocumentSections,
  DocumentSummary,
  DocumentVersion,
  ReviewRecord,
  Template,
  User,
} from './types';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const ACCESS_KEY = 'docuforge_token';
const REFRESH_KEY = 'docuforge_refresh_token';

// AI mapping usually takes seconds, but the backend may retry or fall back to another model.
const AI_TIMEOUT_MS = 180_000;

export const tokens = {
  access: () => localStorage.getItem(ACCESS_KEY),
  refresh: () => localStorage.getItem(REFRESH_KEY),
  set(access: string, refresh: string) {
    localStorage.setItem(ACCESS_KEY, access);
    localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

export const api = axios.create({ baseURL: API_URL, timeout: 30_000 });

api.interceptors.request.use((config) => {
  const token = tokens.access();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// --- silent token refresh ------------------------------------------------------

let onSessionExpired: () => void = () => {};
export function setSessionExpiredHandler(handler: () => void) {
  onSessionExpired = handler;
}

let refreshInFlight: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  const refreshToken = tokens.refresh();
  if (!refreshToken) return null;
  try {
    // Plain axios, not `api`, so a failing refresh can't trigger another refresh.
    const { data } = await axios.post(`${API_URL}/api/v1/auth/refresh`, { refresh_token: refreshToken });
    tokens.set(data.access_token, data.refresh_token);
    return data.access_token as string;
  } catch {
    return null;
  }
}

api.interceptors.response.use(undefined, async (error: AxiosError) => {
  const original = error.config as (InternalAxiosRequestConfig & { _retried?: boolean }) | undefined;
  const isAuthCall = original?.url?.includes('/auth/login') || original?.url?.includes('/auth/refresh');
  if (error.response?.status !== 401 || !original || original._retried || isAuthCall) {
    return Promise.reject(error);
  }
  original._retried = true;
  refreshInFlight ??= refreshAccessToken().finally(() => {
    refreshInFlight = null;
  });
  const newToken = await refreshInFlight;
  if (!newToken) {
    tokens.clear();
    onSessionExpired();
    return Promise.reject(error);
  }
  original.headers.Authorization = `Bearer ${newToken}`;
  return api(original);
});

/** Human-readable message from an API error (backend envelope, FastAPI validation, or network). */
export function errorMessage(error: unknown, fallback = 'Something went wrong'): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as
      | { error?: { message?: string }; detail?: string | Array<{ msg?: string }> }
      | undefined;
    if (data?.error?.message) return data.error.message;
    if (typeof data?.detail === 'string') return data.detail;
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) return data.detail[0].msg;
    if (error.code === 'ECONNABORTED') return 'The request timed out. Please try again.';
    if (!error.response) return 'Cannot reach the server. Is the backend running?';
  }
  return fallback;
}

// --- endpoints -----------------------------------------------------------------

export const authApi = {
  login: async (email: string, password: string) => {
    const { data } = await api.post('/api/v1/auth/login', { email, password });
    tokens.set(data.access_token, data.refresh_token);
  },
  me: async (): Promise<User> => (await api.get('/api/v1/auth/me')).data,
  logout: async () => {
    const refreshToken = tokens.refresh();
    try {
      await api.post('/api/v1/auth/logout', { refresh_token: refreshToken });
    } finally {
      tokens.clear();
    }
  },
};

export const adminApi = {
  stats: async () => (await api.get('/api/v1/admin/stats')).data,
};

export const usersApi = {
  list: async () => (await api.get('/api/v1/users')).data,
};

export const departmentsApi = {
  list: async () => (await api.get('/api/v1/departments')).data,
};

export const templatesApi = {
  list: async (): Promise<Template[]> => (await api.get('/api/v1/templates')).data,
};

const docs = '/api/v1/documents';

export const documentsApi = {
  list: async (): Promise<DocumentSummary[]> => (await api.get(docs)).data,
  get: async (id: string): Promise<DocumentDetail> => (await api.get(`${docs}/${id}`)).data,
  paste: async (body: { content: string; title?: string; template_id?: string }): Promise<DocumentDetail> =>
    (await api.post(`${docs}/paste`, body)).data,
  upload: async (file: File, title?: string, templateId?: string): Promise<DocumentDetail> => {
    const form = new FormData();
    form.append('file', file);
    if (title) form.append('title', title);
    if (templateId) form.append('template_id', templateId);
    return (await api.post(`${docs}/upload`, form, { timeout: 120_000 })).data;
  },
  map: async (id: string, body: { template_id?: string; force?: boolean } = {}): Promise<DocumentSections> =>
    (await api.post(`${docs}/${id}/map`, body, { timeout: AI_TIMEOUT_MS })).data,
  sections: async (id: string): Promise<DocumentSections> => (await api.get(`${docs}/${id}/sections`)).data,
  fill: async (id: string, key: string, content: string): Promise<DocumentSections> =>
    (await api.put(`${docs}/${id}/sections/${encodeURIComponent(key)}`, { content })).data,
  skip: async (id: string, key: string): Promise<DocumentSections> =>
    (await api.post(`${docs}/${id}/sections/${encodeURIComponent(key)}/skip`)).data,
  restore: async (id: string, key: string): Promise<DocumentSections> =>
    (await api.post(`${docs}/${id}/sections/${encodeURIComponent(key)}/restore`)).data,
  skipOptional: async (id: string): Promise<DocumentSections> =>
    (await api.post(`${docs}/${id}/sections/skip-optional`)).data,
  generate: async (id: string): Promise<DocumentVersion> =>
    (await api.post(`${docs}/${id}/generate`, undefined, { timeout: 120_000 })).data,
  versions: async (id: string): Promise<DocumentVersion[]> => (await api.get(`${docs}/${id}/versions`)).data,
  /** Fetch with the auth header (a plain link can't send it), then hand the file to the browser. */
  download: async (id: string, version: DocumentVersion) => {
    const { data } = await api.get(`${docs}/${id}/versions/${version.version_number}/download`, {
      responseType: 'blob',
      timeout: 120_000,
    });
    const url = URL.createObjectURL(data as Blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = version.file_name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  },
  downloadPdf: async (id: string, version: DocumentVersion) => {
    const { data } = await api.get(`${docs}/${id}/versions/${version.version_number}/pdf`, {
      responseType: 'blob',
      timeout: 120_000,
    });
    const url = URL.createObjectURL(data as Blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = version.pdf_file_name || `document-v${version.version_number}.pdf`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  },
  submitReview: async (id: string): Promise<ReviewRecord> =>
    (await api.post(`${docs}/${id}/submit-review`)).data,
  reviews: async (id: string): Promise<ReviewRecord[]> =>
    (await api.get(`${docs}/${id}/reviews`)).data,
  resolveReview: async (
    id: string,
    reviewId: string,
    status: 'approved' | 'rejected' | 'changes_requested',
    comment?: string,
  ): Promise<ReviewRecord> =>
    (await api.post(`${docs}/${id}/reviews/${reviewId}/resolve`, { status, comment })).data,
};
