/** @fileoverview React Query mutation for submitting feedback / a problem report (toast on settle). */
import { useMutation } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { submitFeedback } from '../api/feedbackApi';
import type { FeedbackCreateRequest } from '../schemas/feedback';

export const useSubmitFeedback = () => {
  const { t } = useTranslation();
  return useMutation({
    mutationFn: (body: FeedbackCreateRequest) => submitFeedback(body),
    onSuccess: () => toast.success(t('feedback.toast.sent')),
    onError: (e: Error) => toast.error(e.message || t('feedback.toast.failed')),
  });
};
