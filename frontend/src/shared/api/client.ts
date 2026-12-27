/** Axios client. Bearer-token auth: a request interceptor sends `Authorization: Bearer <token>` from the
 * token in localStorage (see ./token). Normalises FastAPI errors to ApiError(message, status). */
import axios, { AxiosError } from 'axios';
import { getToken } from './token';

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? '', // dev: Vite proxies /api → backend
  headers: { 'Content-Type': 'application/json' },
});

apiClient.interceptors.request.use((config) => {
  const token = getToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

/** Error carrying the HTTP status (so callers can distinguish 401 from transient failures) and the
 * server's stable error code (so callers can map a specific reason to a localized message). */
export class ApiError extends Error {
  status?: number;
  code?: string;
  constructor(message: string, status?: number, code?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

type ApiErrorBody = {
  detail?: string | { msg?: string }[];
  error?: string;
};

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorBody>) => {
    const data = error.response?.data;
    let message = 'Something went wrong.';
    if (data?.detail && typeof data.detail === 'string') message = data.detail;
    else if (Array.isArray(data?.detail) && data!.detail[0]?.msg) message = data!.detail[0].msg!;
    else if (typeof data?.error === 'string') message = data.error;
    else if (error.message) message = error.message;
    const code = typeof data?.error === 'string' ? data.error : undefined;
    return Promise.reject(new ApiError(message.slice(0, 160), error.response?.status, code));
  },
);
