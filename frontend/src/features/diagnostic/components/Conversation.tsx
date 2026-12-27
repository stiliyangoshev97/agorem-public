/** @fileoverview The interview: one calm question at a time, a conversation rather than a numbered quiz.
 * No progress count and no total are shown (the person never knows how many questions remain). A single
 * calm cream surface throughout, consistent from question to question. */
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useTranslation } from 'react-i18next';
import { Button, Heading, Text, Textarea } from '@/shared/components/ui';
import { FadeIn } from '@/shared/components/motion';
import { answerFormSchema, type AnswerFormValues } from '../schemas/diagnostic';

export function Conversation({
  question,
  onSubmit,
}: {
  question: string;
  onSubmit: (answer: string) => void;
}) {
  const { t } = useTranslation();
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<AnswerFormValues>({ resolver: zodResolver(answerFormSchema) });

  const submit = handleSubmit((values) => {
    onSubmit(values.answer);
    reset({ answer: '' });
  });

  return (
    <FadeIn key={question}>
      <div className="flex items-center gap-3.5">
        <span aria-hidden className="h-px w-8 bg-ink/20" />
        <span className="font-sans text-sm uppercase tracking-[0.2em] text-muted">
          {t('diagnostic.interview.kicker')}
        </span>
      </div>

      <Heading as="h2" level={2} className="mt-6">
        {question}
      </Heading>
      <Text className="mt-3 text-sm text-muted">{t('diagnostic.answer.reassure')}</Text>

      <form onSubmit={submit} className="mt-8 space-y-4">
        <Textarea
          id="diagnostic-answer"
          rows={5}
          maxLength={1500}
          autoFocus
          placeholder={t('diagnostic.answer.placeholder')}
          error={errors.answer ? t('diagnostic.answer.error') : undefined}
          {...register('answer')}
        />
        <Button type="submit" size="lg">
          {t('diagnostic.answer.submit')}
        </Button>
      </form>
    </FadeIn>
  );
}
