/** @fileoverview Info API calls (Zod-parsed at the boundary) + query-key factory. */
import { apiClient } from '@/shared/api/client';
import { infoQuestionsResponseSchema, type InfoQuestionsResponse } from '../schemas/info';

export const infoKeys = {
  all: ['info'] as const,
  questions: () => [...infoKeys.all, 'questions'] as const,
};

export const getInfoQuestions = async (): Promise<InfoQuestionsResponse> => {
  const { data } = await apiClient.get('/api/info/questions');
  return infoQuestionsResponseSchema.parse(data);
};
