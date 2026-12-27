/** @fileoverview Knowledge Assistant API client + React Query key factory. Responses are Zod-parsed.
 *  The ask endpoint streams (text/event-stream), so it is consumed with fetch + a ReadableStream reader
 *  rather than the axios client. */
import { ApiError, apiClient } from '@/shared/api/client';
import {
  type AddSourceResponse,
  type AskDone,
  type AskTurn,
  type AssistantResponse,
  type RoomMetaResponse,
  type SourcesListResponse,
  type SuggestedQuestion,
  type SuggestedQuestionsResponse,
  type UnlockResponse,
  addSourceResponseSchema,
  askDoneSchema,
  assistantResponseSchema,
  passwordResponseSchema,
  regenerateLinkResponseSchema,
  roomMetaResponseSchema,
  sourcesListResponseSchema,
  suggestedQuestionsResponseSchema,
  unlockResponseSchema,
} from '../schemas/knowledgeAssistant';

const BASE = '/api/knowledge-assistant';
const API_BASE = import.meta.env.VITE_API_URL ?? '';

export const knowledgeKeys = {
  all: ['knowledge-assistant'] as const,
  assistant: () => [...knowledgeKeys.all, 'assistant'] as const,
  sources: () => [...knowledgeKeys.all, 'sources'] as const,
  room: (token: string) => [...knowledgeKeys.all, 'room', token] as const,
};

// ── owner ──
export const getAssistant = async (): Promise<AssistantResponse> => {
  const { data } = await apiClient.get(BASE);
  return assistantResponseSchema.parse(data);
};

export const listSources = async (): Promise<SourcesListResponse> => {
  const { data } = await apiClient.get(`${BASE}/sources`);
  return sourcesListResponseSchema.parse(data);
};

export const addSource = async (args: {
  file?: File | null;
  text?: string | null;
  turnstileToken: string | null;
}): Promise<AddSourceResponse> => {
  const form = new FormData();
  if (args.file) form.append('file', args.file);
  if (args.text) form.append('text', args.text);
  if (args.turnstileToken) form.append('turnstile_token', args.turnstileToken);
  const { data } = await apiClient.postForm(`${BASE}/sources`, form);
  return addSourceResponseSchema.parse(data);
};

export const removeSource = async (id: string): Promise<AssistantResponse> => {
  const { data } = await apiClient.delete(`${BASE}/sources/${id}`);
  return assistantResponseSchema.parse(data);
};

export const updateSuggestedQuestions = async (
  questions: SuggestedQuestion[],
): Promise<SuggestedQuestionsResponse> => {
  const { data } = await apiClient.put(`${BASE}/suggested-questions`, { questions });
  return suggestedQuestionsResponseSchema.parse(data);
};

export const setPassword = async (password: string | null) => {
  const { data } = await apiClient.put(`${BASE}/password`, { password });
  return passwordResponseSchema.parse(data);
};

export const regenerateLink = async () => {
  const { data } = await apiClient.post(`${BASE}/link/regenerate`);
  return regenerateLinkResponseSchema.parse(data);
};

// ── public ask surface ──
export const getRoomMeta = async (token: string): Promise<RoomMetaResponse> => {
  const { data } = await apiClient.get(`${BASE}/ask/${token}`);
  return roomMetaResponseSchema.parse(data);
};

export const unlockRoom = async (args: {
  token: string;
  password: string;
  turnstileToken: string | null;
}): Promise<UnlockResponse> => {
  const { data } = await apiClient.post(`${BASE}/ask/${args.token}/unlock`, {
    password: args.password,
    turnstile_token: args.turnstileToken,
  });
  return unlockResponseSchema.parse(data);
};

/** POST the question and consume the streamed answer. `onToken` fires for each delta as it arrives; the
 *  returned promise resolves with the terminal `done` payload (the final, de-dashed answer). A non-2xx
 *  response (401 room_locked, 422, rate limit) throws an `ApiError` carrying the backend code, so the page
 *  can re-gate or show a calm message exactly like the rest of the app. */
export const askRoomStream = async (
  args: {
    token: string;
    question: string;
    history: AskTurn[];
    roomPass: string | null;
    turnstileToken: string | null;
  },
  onToken: (delta: string) => void,
): Promise<AskDone> => {
  const res = await fetch(`${API_BASE}${BASE}/ask/${args.token}`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      question: args.question,
      history: args.history,
      room_pass: args.roomPass,
      turnstile_token: args.turnstileToken,
    }),
  });

  if (!res.ok || !res.body) {
    let code: string | undefined;
    let message = 'Request failed';
    try {
      const body = await res.json();
      code = body?.code ?? body?.detail?.code;
      message = body?.message ?? body?.detail?.message ?? message;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(message, res.status, code);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let done: AskDone | null = null;

  for (;;) {
    const chunk = await reader.read();
    if (chunk.done) break;
    buffer += decoder.decode(chunk.value, { stream: true });
    let sep: number;
    while ((sep = buffer.indexOf('\n\n')) !== -1) {
      const frame = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      const event = frame.match(/^event:\s*(.+)$/m)?.[1]?.trim();
      const dataLine = frame.match(/^data:\s*([\s\S]+)$/m)?.[1];
      if (!event || !dataLine) continue;
      let payload: unknown;
      try {
        payload = JSON.parse(dataLine);
      } catch {
        continue;
      }
      if (event === 'token') {
        onToken(String((payload as { delta?: string }).delta ?? ''));
      } else if (event === 'done') {
        done = askDoneSchema.parse(payload);
      }
    }
  }

  return done ?? { answer: '', available: true };
};
