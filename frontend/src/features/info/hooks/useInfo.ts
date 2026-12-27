/** @fileoverview React Query hooks for the Info feature (the clickable Q&A). */
import { useQuery } from '@tanstack/react-query';
import { getInfoQuestions, infoKeys } from '../api/infoApi';

/** Curated clickable questions. Fetched lazily (only when the panel is open). */
export const useInfoQuestions = (enabled: boolean) =>
  useQuery({
    queryKey: infoKeys.questions(),
    queryFn: () => getInfoQuestions(),
    enabled,
    staleTime: 10 * 60_000, // curated content changes rarely
  });
