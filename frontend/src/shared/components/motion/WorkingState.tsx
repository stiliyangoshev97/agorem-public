/** @fileoverview WorkingState — a calm, honest "we are working" panel for a long run (a contract read, a
 * diagnostic turn). One clear caption says what is happening now; a slim ink track moves forward so it
 * always reads as alive but never claims a precise percentage and never fills before the real result
 * arrives. Driven by the real phase when the caller knows it (`activeStep`, e.g. the diagnostic stream);
 * otherwise it advances the caption on a calm timer (the scan is one opaque request). For a long single
 * request the caller passes `expectedSeconds` (the track paces against that estimate so a long read never
 * reads as frozen). The caption sits in a fixed two-line slot, so the bar holds one position and never
 * shifts when the caption changes length. Keep captions short (one line, two at most); put any "this takes
 * a few minutes, keep the tab open" guidance in the surrounding page copy (the product How it works), not
 * crammed into a caption. No ticking clock. Cream surface, ink hairline only, no new colour. Reduced-motion aware. Reusable. */
import { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { Text } from '@/shared/components/ui';

const STEP_MS = 3200; // how long each caption holds when there is no real phase signal and no estimate
const TRICKLE_MS = 220; // how often the unpaced bar eases forward
const TICK_MS = 250; // how often the paced bar + elapsed clock update
const CEILING = 0.94; // the bar moves toward this and holds; only the real result reaches 100%
const APPROACH = 0.045; // fraction of the remaining distance covered each tick (gives the deceleration)
const STATIC_FILL = 0.4; // reduced-motion, unpaced: a calm, honest partial track (no animation)

export function WorkingState({
  steps,
  activeStep,
  expectedSeconds,
}: {
  steps: string[];
  activeStep?: number;
  expectedSeconds?: number;
}) {
  const reduce = useReducedMotion();
  const [timedStep, setTimedStep] = useState(0);
  const [progress, setProgress] = useState(reduce ? STATIC_FILL : 0.06);
  const [elapsedMs, setElapsedMs] = useState(0);

  const driven = activeStep != null;
  const expected = expectedSeconds ?? 0;
  const paced = !driven && expected > 0;
  const index = Math.min(Math.max(driven ? activeStep : timedStep, 0), Math.max(steps.length - 1, 0));
  const caption = steps[index] ?? steps[0] ?? '';

  // Caption advance: spread the captions across the estimate when paced, else a fixed calm hold.
  const stepMs = paced ? Math.max((expected * 1000) / Math.max(steps.length, 1), 1) : STEP_MS;
  useEffect(() => {
    if (reduce || driven || steps.length <= 1) return;
    const id = setInterval(() => setTimedStep((n) => Math.min(n + 1, steps.length - 1)), stepMs);
    return () => clearInterval(id);
  }, [reduce, driven, steps.length, stepMs]);

  // Elapsed clock: the "still working" signal a long single request needs (no per-phase stream to show).
  useEffect(() => {
    if (!paced) return;
    const id = setInterval(() => setElapsedMs((ms) => ms + TICK_MS), TICK_MS);
    return () => clearInterval(id);
  }, [paced]);

  // Unpaced bar: the original trickle-and-decelerate (used when there is no time estimate).
  useEffect(() => {
    if (reduce || paced) return;
    const id = setInterval(() => setProgress((p) => p + (CEILING - p) * APPROACH), TRICKLE_MS);
    return () => clearInterval(id);
  }, [reduce, paced]);

  // The track only ever moves forward. A caller whose estimate arrives late (unpaced, then paced from a zero
  // clock) or grows mid-run would otherwise rewind the bar, which reads as the work restarting. The high
  // water mark resets with the component, and every caller unmounts it when the run ends, so a new run
  // starts from zero.
  const raw = paced
    ? Math.min(elapsedMs / 1000 / expected, CEILING)
    : reduce
      ? STATIC_FILL
      : progress;
  const highWater = useRef(0);
  const fill = Math.max(raw, highWater.current);
  highWater.current = fill;

  return (
    <div className="py-12 sm:py-16" role="status" aria-live="polite" aria-busy="true">
      <div className="flex min-h-[3.5rem] items-center">
        <AnimatePresence mode="wait">
          <motion.div
            key={caption}
            initial={reduce ? false : { opacity: 0, y: 3 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reduce ? undefined : { opacity: 0, y: -3 }}
            transition={{ duration: 0.45, ease: 'easeInOut' }}
          >
            <Text size="lg" className="max-w-md font-medium">
              {caption}
            </Text>
          </motion.div>
        </AnimatePresence>
      </div>
      <div className="mt-5 h-1.5 w-full max-w-md overflow-hidden rounded-full bg-ink/10">
        <motion.div
          className="h-full rounded-full bg-ink"
          initial={false}
          animate={{ width: `${Math.round(fill * 100)}%` }}
          transition={reduce ? { duration: 0 } : { duration: (paced ? TICK_MS : TRICKLE_MS) / 1000, ease: 'linear' }}
        />
      </div>
    </div>
  );
}
