/** @fileoverview The signature-capture modal: DRAW with a finger or mouse, or TYPE your name. Either way
 * it produces a small PNG (the visible signature the server stamps onto the document) plus its aspect
 * ratio (so the placed box keeps the signature's shape). No dates, no extra fields: just the signature.
 * Calm: a cream sheet (a bottom sheet on mobile), one easing, reduced-motion safe (no transforms here). */
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import SignaturePad from 'signature_pad';
import { Button, ChoiceToggle, Heading, Input, Text } from '@/shared/components/ui';

const INK = '#1C1813';

/** Rasterise a typed name to a PNG on a serif face (the brand display font), trimmed to the text width. */
function typedNameToPng(name: string): { png: string; aspect: number } | null {
  const text = name.trim();
  if (!text) return null;
  const scale = 3; // crisp on retina + when scaled up in the PDF overlay
  const fontPx = 64;
  const measure = document.createElement('canvas').getContext('2d');
  if (!measure) return null;
  const font = `italic ${fontPx}px "Cormorant Garamond", Georgia, serif`;
  measure.font = font;
  const textWidth = Math.ceil(measure.measureText(text).width);
  const padX = 24;
  const w = textWidth + padX * 2;
  const h = Math.round(fontPx * 1.6);
  const canvas = document.createElement('canvas');
  canvas.width = w * scale;
  canvas.height = h * scale;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;
  ctx.scale(scale, scale);
  ctx.font = font;
  ctx.fillStyle = INK;
  ctx.textBaseline = 'middle';
  ctx.fillText(text, padX, h / 2);
  return { png: canvas.toDataURL('image/png'), aspect: w / h };
}

export interface SignatureResult {
  /** base64 PNG WITHOUT the `data:image/png;base64,` prefix (what the server expects). */
  pngBase64: string;
  /** width / height of the signature image, so the placed box keeps its shape. */
  aspect: number;
}

function stripPrefix(dataUrl: string): string {
  const comma = dataUrl.indexOf(',');
  return comma >= 0 ? dataUrl.slice(comma + 1) : dataUrl;
}

export function SignatureModal({
  defaultName,
  onUse,
  onClose,
}: {
  defaultName: string;
  onUse: (result: SignatureResult) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [mode, setMode] = useState<'draw' | 'type'>('draw');
  const [typed, setTyped] = useState(defaultName);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const padRef = useRef<SignaturePad | null>(null);

  useEffect(() => {
    if (mode !== 'draw' || !canvasRef.current) return;
    const canvas = canvasRef.current;
    const ratio = Math.max(window.devicePixelRatio || 1, 1);
    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      canvas.width = rect.width * ratio;
      canvas.height = rect.height * ratio;
      const ctx = canvas.getContext('2d');
      ctx?.scale(ratio, ratio);
      padRef.current?.clear();
    };
    const pad = new SignaturePad(canvas, { penColor: INK, backgroundColor: 'rgba(0,0,0,0)' });
    padRef.current = pad;
    resize();
    window.addEventListener('resize', resize);
    return () => {
      window.removeEventListener('resize', resize);
      pad.off();
      padRef.current = null;
    };
  }, [mode]);

  const handleClear = () => padRef.current?.clear();

  const handleUse = () => {
    if (mode === 'draw') {
      const pad = padRef.current;
      if (!pad || pad.isEmpty()) return;
      const canvas = canvasRef.current!;
      onUse({ pngBase64: stripPrefix(pad.toDataURL('image/png')), aspect: canvas.width / canvas.height });
      return;
    }
    const made = typedNameToPng(typed);
    if (!made) return;
    onUse({ pngBase64: stripPrefix(made.png), aspect: made.aspect });
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-ink/40 sm:items-center"
      role="dialog"
      aria-modal="true"
      aria-label={t('aiagreements.sign.addSignature')}
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg rounded-t-2xl bg-cream p-6 shadow-soft sm:rounded-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <Heading as="h2" level={4}>
          {t('aiagreements.sign.addSignature')}
        </Heading>

        <div className="mt-5">
          <ChoiceToggle
            ariaLabel={t('aiagreements.sign.addSignature')}
            value={mode}
            onChange={(v) => setMode(v)}
            options={[
              { value: 'draw', label: t('aiagreements.sign.draw') },
              { value: 'type', label: t('aiagreements.sign.type') },
            ]}
          />
        </div>

        <div className="mt-5">
          {mode === 'draw' ? (
            <div className="space-y-3">
              <canvas
                ref={canvasRef}
                className="h-44 w-full touch-none rounded-2xl border border-ink/20 bg-cream"
              />
              <button
                type="button"
                onClick={handleClear}
                className="text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
              >
                {t('aiagreements.sign.clear')}
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              <Input
                id="ai-agreements-typed"
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                placeholder={t('aiagreements.sign.typePlaceholder')}
                maxLength={120}
              />
              <div className="flex h-44 items-center justify-center overflow-hidden rounded-2xl border border-ink/20 bg-cream px-4">
                <span className="max-w-full break-words text-center font-serif text-4xl italic text-ink">{typed || ' '}</span>
              </div>
            </div>
          )}
        </div>

        <div className="mt-6 flex items-center justify-end gap-3">
          <Button variant="secondary" onClick={onClose}>
            {t('aiagreements.sign.cancel')}
          </Button>
          <Button onClick={handleUse} disabled={mode === 'type' && !typed.trim()}>
            {t('aiagreements.sign.useIt')}
          </Button>
        </div>

        <Text variant="muted" size="sm" className="mt-4 leading-relaxed">
          {t('aiagreements.sign.eidas')}
        </Text>
      </div>
    </div>
  );
}
