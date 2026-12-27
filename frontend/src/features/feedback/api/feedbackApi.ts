/** @fileoverview API client for the client feedback channel: submit a feedback / problem report. */
import { apiClient } from '@/shared/api/client';
import {
  feedbackCreateResponseSchema,
  type FeedbackCreateRequest,
  type FeedbackCreateResponse,
} from '../schemas/feedback';

export const submitFeedback = async (
  body: FeedbackCreateRequest,
): Promise<FeedbackCreateResponse> => {
  const { data } = await apiClient.post('/api/feedback', body);
  return feedbackCreateResponseSchema.parse(data);
};
