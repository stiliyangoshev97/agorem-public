/** @fileoverview The diagnostic: identity-first (0.70.0). The conversation costs AI on every answer, so a
 *  visitor proves a real email BEFORE it begins. A signed-in owner starts straight away; an anonymous one
 *  signs in first (the passwordless login), then drops into the conversation. It ends in an honest,
 *  designed assessment. A returning owner inside the 14-day window is shown his existing report instead. */
import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, Container, Heading, PageHeader, Section, Text } from '@/shared/components/ui';
import { FadeIn, PageTransition, WorkingState } from '@/shared/components/motion';
import { setPostLoginRedirect } from '@/shared/lib/postLoginRedirect';
import { useTurnstile } from '@/shared/components/turnstile/useTurnstile';
import { useMe } from '@/features/auth/hooks/useAuth';
import { matchingKeys } from '@/features/matching/api/matchingApi';
import {
  useActiveDiagnostic,
  useAnswerDiagnostic,
  useReport,
  useReportStream,
  useStartDiagnostic,
  useVerifyDiagnosticSignedIn,
} from '../hooks/useDiagnostic';
import { Conversation } from '../components/Conversation';
import { ReportView } from '../components/ReportView';

type Phase = 'intro' | 'interview' | 'generating' | 'report';
const AUTOSTART_KEY = 'agorem_diagnostic_autostart';

export function DiagnosticPage() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [phase, setPhase] = useState<Phase>('intro');
  const [sessionId, setSessionId] = useState('');
  const [question, setQuestion] = useState('');
  const [genPhase, setGenPhase] = useState('evaluating');
  const [genSlow, setGenSlow] = useState(false);
  const [finalizing, setFinalizing] = useState(false);
  const [cooldownAt, setCooldownAt] = useState<string | null>(null);
  const [cooldownWish, setCooldownWish] = useState(false);
  const [unclearHint, setUnclearHint] = useState(false);
  const [pendingFinalize, setPendingFinalize] = useState(false);
  const resumeAttempted = useRef(false);

  const me = useMe();
  const isSignedIn = Boolean(me.data?.user);
  const turnstile = useTurnstile('diagnostic_start');
  const start = useStartDiagnostic();
  const answer = useAnswerDiagnostic(sessionId);
  const verifySignedIn = useVerifyDiagnosticSignedIn(sessionId);
  const report = useReport(sessionId, phase === 'generating' || phase === 'report');
  useReportStream(sessionId, { enabled: phase === 'generating', onProgress: setGenPhase });

  // Resume on entry: does the signed-in owner have an unfinished diagnostic to pick up? A cheap read, no AI.
  const active = useActiveDiagnostic(isSignedIn && phase === 'intro');

  // Drop the returning owner straight back into his unfinished diagnostic (once), routed by status.
  useEffect(() => {
    if (resumeAttempted.current || phase !== 'intro') return;
    if (!active.data?.active || !active.data.id) return;
    resumeAttempted.current = true;
    setSessionId(active.data.id);
    if (active.data.status === 'awaiting_verification') {
      // The interview finished but verify never landed (browser closed at the seam): finalize it.
      setFinalizing(true);
      setPendingFinalize(true);
      setPhase('interview');
    } else if (active.data.status === 'verified') {
      setPhase('generating'); // the report is already in flight; the poll + SSE resolve it
    } else {
      setQuestion(active.data.question ?? '');
      setPhase('interview');
    }
  }, [active.data, phase]);

  // Finalize a resumed awaiting_verification session once its id is in state (cookie-proven verify, no code).
  useEffect(() => {
    if (!pendingFinalize || !sessionId) return;
    setPendingFinalize(false);
    verifySignedIn.mutate(undefined, {
      onSuccess: () => setPhase('generating'),
      onError: (e) => {
        setFinalizing(false);
        setPhase('intro');
        toast.error((e as Error).message);
      },
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingFinalize, sessionId]);

  useEffect(() => {
    if (phase === 'generating' && report.data?.status === 'completed') {
      setPhase('report');
      void qc.invalidateQueries({ queryKey: matchingKeys.all });
    }
  }, [phase, report.data?.status, qc]);

  useEffect(() => {
    if (phase !== 'generating') {
      setGenSlow(false);
      return;
    }
    const timer = setTimeout(() => setGenSlow(true), 45_000);
    return () => clearTimeout(timer);
  }, [phase]);

  const begin = async () => {
    // Wait for the invisible bot check before the interview seeds its first question. Reading a token
    // synchronously would send null and the server would 403 a real person (the 0.150.11 race).
    const turnstileToken = await turnstile.getToken();
    if (turnstile.enabled && !turnstileToken) {
      toast.error(t('common.botCheck.unavailable'));
      return;
    }
    start.mutate(turnstileToken, {
      onSuccess: (res) => {
        setSessionId(res.id);
        if (res.status === 'cooldown') {
          // A recent assessment exists: show it, with the date a new one unlocks. No AI was spent.
          setCooldownAt(res.available_at ?? null);
          setCooldownWish(res.wish_submitted); // hide the wish box if he already left one (flash-free, before the report fetch lands)
          setPhase('report');
        } else {
          setQuestion(res.question ?? '');
          setPhase('interview');
        }
      },
      onSettled: () => turnstile.reset(), // the token is single-use
    });
  };

  const handleBegin = () => {
    if (!isSignedIn) {
      // Prove a real email before any AI spend. Reuse the passwordless login and return here to begin.
      sessionStorage.setItem(AUTOSTART_KEY, '1');
      setPostLoginRedirect('/diagnostic');
      navigate('/login');
      return;
    }
    void begin();
  };

  // Returning from login already signed in (the autostart flag set above) → straight into the conversation,
  // unless he has an unfinished diagnostic, in which case the resume effect picks it up instead of starting new.
  useEffect(() => {
    if (!isSignedIn || phase !== 'intro') return;
    if (!sessionStorage.getItem(AUTOSTART_KEY)) return;
    if (!active.isFetched) return; // wait until we know whether to resume
    sessionStorage.removeItem(AUTOSTART_KEY);
    if (!active.data?.active) void begin(); // awaits the bot check inside, exactly like the button
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isSignedIn, phase, active.isFetched, active.data]);

  const handleAnswer = (text: string) => {
    setUnclearHint(false);
    answer.mutate(text, {
      onSuccess: (res) => {
        if (res.interview_complete) {
          // The interview is over; nothing more will be asked. Move straight to the analyzing screen
          // (one continuous screen through finalization and generation), never the between-questions
          // interlude. Identity proven at sign-in: finalize with no code, then generate.
          setFinalizing(true);
          verifySignedIn.mutate(undefined, {
            onSuccess: () => setPhase('generating'),
            onError: (e) => {
              setFinalizing(false);
              toast.error((e as Error).message);
            },
          });
        } else {
          // An unintelligible answer re-serves the same question with a calm note; a clear one advances.
          setQuestion(res.question ?? '');
          setUnclearHint(Boolean(res.unclear));
        }
      },
      onError: (e) => toast.error((e as Error).message),
    });
  };

  // The report is a wide, top-anchored document (also the cooldown view of a recent assessment).
  if (phase === 'report') {
    return (
      <PageTransition>
        <Container className="max-w-3xl py-16 sm:py-20">
          {cooldownAt && (
            <div className="mb-10">
              <Text variant="muted" className="leading-relaxed">
                {t('diagnostic.cooldown.note', {
                  date: new Date(cooldownAt).toLocaleDateString(i18n.language, {
                    year: 'numeric',
                    month: 'long',
                    day: 'numeric',
                  }),
                })}
              </Text>
            </div>
          )}
          <ReportView sessionId={sessionId} wishSubmitted={report.data?.wish_submitted ?? cooldownWish} />
        </Container>
      </PageTransition>
    );
  }

  return (
    <PageTransition>
      <Section
        surface="cream"
        container={false}
        className="flex min-h-[calc(100vh-4.5rem)] items-center py-16 sm:py-20"
      >
        <Container className="flex w-full max-w-2xl flex-col justify-center">
          {phase === 'intro' &&
            (start.isPending || active.isLoading ? (
              // Hold the calm loading while we check for an unfinished diagnostic, so the intro never
              // flashes before a returning owner is dropped back into his conversation.
              <FadeIn>
                <WorkingState steps={[t('diagnostic.begin.working'), t('diagnostic.begin.question')]} />
              </FadeIn>
            ) : (
              <FadeIn>
                <PageHeader
                  eyebrow={t('diagnostic.intro.kicker')}
                  title={t('diagnostic.intro.title')}
                  lede={t('diagnostic.intro.lede')}
                />
                <div className="mt-10">
                  <Button size="lg" onClick={handleBegin} disabled={turnstile.solving}>
                    {t('diagnostic.intro.begin')}
                  </Button>
                  {/* Invisible to a real visitor; it only ever surfaces a challenge for an automated one. */}
                  {isSignedIn && turnstile.widget}
                </div>
                <div className="mt-12 max-w-2xl border-t border-ink/10 pt-6">
                  <Text variant="muted" className="text-sm">
                    {isSignedIn ? t('diagnostic.intro.note') : t('diagnostic.intro.signinNote')}
                  </Text>
                </div>
              </FadeIn>
            ))}

          {phase === 'interview' && !finalizing &&
            (answer.isPending ? (
              <FadeIn>
                <WorkingState steps={[t('diagnostic.answer.working'), t('diagnostic.answer.next')]} />
              </FadeIn>
            ) : (
              <>
                {unclearHint && (
                  <Text variant="muted" className="mb-6 text-sm">
                    {t('diagnostic.answer.unclear')}
                  </Text>
                )}
                <Conversation question={question} onSubmit={handleAnswer} />
              </>
            ))}

          {(phase === 'generating' || (phase === 'interview' && finalizing)) && (
            <FadeIn>
              <div className="flex items-center gap-3.5">
                <span aria-hidden className="h-px w-8 bg-ink/20" />
                <span className="font-sans text-sm uppercase tracking-[0.2em] text-muted">
                  {t('diagnostic.report.kicker')}
                </span>
              </div>
              <Heading as="h2" level={2} className="mt-5">
                {t('diagnostic.generating.title')}
              </Heading>
              <div className="mt-8">
                <WorkingState
                  steps={[t('diagnostic.generating.evaluating'), t('diagnostic.generating.writing')]}
                  activeStep={genPhase === 'writing' ? 1 : 0}
                />
              </div>
              {genSlow && (
                <Text variant="muted" className="mt-4 text-sm">
                  {t('diagnostic.generating.slow')}
                </Text>
              )}
              <Text variant="muted" className="mt-2 text-sm">
                {t('diagnostic.signedin.saved')}
              </Text>
            </FadeIn>
          )}
        </Container>
      </Section>
    </PageTransition>
  );
}
