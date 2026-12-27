/** @fileoverview Sign on the document. The owner's own contract renders read-only (react-pdf); the owner
 * adds a signature (draw or type), which drops onto the page centre at once (like a note). He can then tap
 * the document to place the SAME signature again, on any line or page (a contract often needs it in more
 * than one field), and each copy drags to move and resizes at the corner independently, or is removed with
 * its own ×. He may ALSO add his own short free-text notes (a date the contract does not print, a name) and
 * drag each onto the page the same way; the app fills in nothing on its own. Placements and notes are
 * captured as fractions of the rendered page (top-left origin, 0..1) and posted with the signature PNG;
 * the server owns the bytes and stamps the one signature image at every placement. At least one placement
 * is required; notes are optional. Works on touch + mouse (pointer events); calm, reduced-motion safe. */
import { useEffect, useMemo, useRef, useState } from 'react';
import { Document, Page } from 'react-pdf';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, Heading, Input, Spinner, Text } from '@/shared/components/ui';
import { aiAgreementsKeys, fetchSourcePdf } from '../api/aiAgreementsApi';
import { useEvaluation, useSign } from '../hooks/useAiAgreements';
import type { SignResponse } from '../schemas/aiAgreements';
import { SignatureModal, type SignatureResult } from './SignatureModal';
import '../lib/pdf';

interface Placed {
  page: number; // 0-based
  x: number;
  y: number;
  w: number;
  h: number;
}

interface PlacedSignature extends Placed {
  id: string;
}

interface Note extends Placed {
  id: string;
  text: string;
}

const INK = '#1C1813';
const DEFAULT_W = 0.3;
const MIN_W = 0.06;
// A signature box never fills a whole page; cap its height so an unusually wide source page cannot push the
// aspect-derived height past 1 (which the server rejects as off-page). Normal portrait/landscape pages never hit it.
const MAX_H = 0.9;
const MAX_PAGE_WIDTH = 720;
// Free-text notes: the font em-size is this fraction of the box height, matching the server stamper
// (core/pdf _ANNOTATION_FONT_FILL), so what the owner places equals what gets stamped.
const FONT_FILL = 0.82;
const NOTE_FONT_FRAC_DEFAULT = 0.022; // a note's default font size, as a fraction of the page height
const NOTE_FONT_FRAC_MIN = 0.01;
const NOTE_FONT_FRAC_MAX = 0.08;
const NOTE_WIDTH_PAD = 1.06; // a little slack so the server (which shrinks-to-fit width) never has to

let _measureCtx: CanvasRenderingContext2D | null = null;
/** Measure a note's drawn width in px at a px font size, using the same core font the server draws with. */
function measureTextWidthPx(text: string, fontPx: number): number {
  if (!_measureCtx) _measureCtx = document.createElement('canvas').getContext('2d');
  if (!_measureCtx) return text.length * fontPx * 0.5;
  _measureCtx.font = `${fontPx}px Helvetica, Arial, sans-serif`;
  return _measureCtx.measureText(text).width;
}

export function SignView({ evaluationId, onSigned }: { evaluationId: string; onSigned: (r: SignResponse) => void }) {
  const { t } = useTranslation();
  const sign = useSign(evaluationId);

  // The operator's real sign limits, from the server. Never hardcoded here: a client-side copy drifts the
  // moment the setting moves, and the signer only learns of the true cap when the submit is rejected.
  const caps = useEvaluation(evaluationId).data?.sign_caps;

  const pdf = useQuery({
    queryKey: [...aiAgreementsKeys.evaluation(evaluationId), 'pdf'],
    queryFn: () => fetchSourcePdf(evaluationId),
  });

  const containerRef = useRef<HTMLDivElement>(null);
  const pageWrapRef = useRef<HTMLDivElement>(null);
  const noteSeq = useRef(0);
  const sigSeq = useRef(0);
  const [width, setWidth] = useState(600);
  const [pageHeightPx, setPageHeightPx] = useState(0);
  const [numPages, setNumPages] = useState(0);
  const [page, setPage] = useState(1); // 1-based for react-pdf

  const [signerName, setSignerName] = useState('');
  const [signature, setSignature] = useState<SignatureResult | null>(null);
  const [placements, setPlacements] = useState<PlacedSignature[]>([]);
  const [modalOpen, setModalOpen] = useState(false);

  const [notes, setNotes] = useState<Note[]>([]);
  const [noteModalOpen, setNoteModalOpen] = useState(false);
  const [noteDraft, setNoteDraft] = useState('');

  useEffect(() => {
    if (!containerRef.current) return;
    const el = containerRef.current;
    const measure = () => setWidth(Math.min(el.clientWidth, MAX_PAGE_WIDTH));
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const pageRect = () => pageWrapRef.current?.getBoundingClientRect() ?? null;
  const measurePageHeight = () => {
    const r = pageWrapRef.current?.getBoundingClientRect();
    if (r && r.height) setPageHeightPx(r.height);
  };

  /** A signature box centred at (xf, yf) on the current page, its height preserving the signature aspect. */
  const makePlacement = (xf: number, yf: number, aspect: number, pageWidthPx: number, pageHeightUnits: number): PlacedSignature => {
    let w = DEFAULT_W;
    let h = (w * pageWidthPx) / aspect / pageHeightUnits;
    if (h > MAX_H) {
      // a very wide page would push the aspect-preserving box past the page height; cap the height and
      // shrink the width to keep the signature's aspect, so the posted box always sits within the page.
      h = MAX_H;
      w = clamp((h * pageHeightUnits * aspect) / pageWidthPx, MIN_W, DEFAULT_W);
    }
    return {
      id: `s${sigSeq.current++}`,
      page: page - 1,
      x: clamp(xf - w / 2, 0, 1 - w),
      y: clamp(yf - h / 2, 0, 1 - h),
      w,
      h,
    };
  };

  /** Tap an empty spot on the page to drop the signature there (centered on the tap), adding another copy.
   * Stops at the operator's cap and says so, rather than letting the signer build a document the server will
   * refuse. A tap that lands while the caps are still loading is ignored, not guessed at. */
  const handlePlace = (e: React.PointerEvent) => {
    if (!signature || !caps) return;
    if (placements.length >= caps.placements_max) {
      toast.error(t('aiagreements.sign.placementsFull', { count: caps.placements_max }));
      return;
    }
    const rect = pageRect();
    if (!rect) return;
    const xf = (e.clientX - rect.left) / rect.width;
    const yf = (e.clientY - rect.top) / rect.height;
    setPlacements((list) => [...list, makePlacement(xf, yf, signature.aspect, rect.width, rect.height)]);
  };

  const startDrag = (e: React.PointerEvent, id: string) => {
    e.stopPropagation();
    const rect = pageRect();
    const s = placements.find((p) => p.id === id);
    if (!rect || !s) return;
    const startX = e.clientX;
    const startY = e.clientY;
    const origin = { x: s.x, y: s.y };
    (e.target as Element).setPointerCapture(e.pointerId);
    const move = (ev: PointerEvent) => {
      const dx = (ev.clientX - startX) / rect.width;
      const dy = (ev.clientY - startY) / rect.height;
      setPlacements((list) =>
        list.map((it) =>
          it.id === id ? { ...it, x: clamp(origin.x + dx, 0, 1 - it.w), y: clamp(origin.y + dy, 0, 1 - it.h) } : it,
        ),
      );
    };
    const up = () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  };

  const startResize = (e: React.PointerEvent, id: string) => {
    e.stopPropagation();
    const rect = pageRect();
    const s = placements.find((p) => p.id === id);
    if (!rect || !s || !signature) return;
    const startX = e.clientX;
    const startW = s.w;
    const aspect = signature.aspect;
    (e.target as Element).setPointerCapture(e.pointerId);
    const move = (ev: PointerEvent) => {
      const dw = (ev.clientX - startX) / rect.width;
      setPlacements((list) =>
        list.map((it) => {
          if (it.id !== id) return it;
          const w = clamp(startW + dw, MIN_W, 1 - it.x);
          const h = (w * rect.width) / aspect / rect.height;
          return { ...it, w, h: clamp(h, 0.01, 1 - it.y) };
        }),
      );
    };
    const up = () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  };

  const removePlacement = (id: string) => setPlacements((list) => list.filter((s) => s.id !== id));

  /** A note drops at the centre of the current page, sized to its text; the owner then drags it into place. */
  const handleAddNote = () => {
    const text = noteDraft.trim();
    if (!text || !caps) return;
    if (notes.length >= caps.annotations_max) {
      toast.error(t('aiagreements.sign.notesFull', { count: caps.annotations_max }));
      return;
    }
    const ph = pageHeightPx || width * 1.414;
    const pw = width || 1;
    const h = clamp(NOTE_FONT_FRAC_DEFAULT / FONT_FILL, 0.012, 0.2);
    const fontPx = FONT_FILL * h * ph;
    const w = clamp((measureTextWidthPx(text, fontPx) * NOTE_WIDTH_PAD) / pw, 0.04, 0.96);
    setNotes((list) => [
      ...list,
      { id: `n${noteSeq.current++}`, page: page - 1, x: clamp(0.5 - w / 2, 0, 1 - w), y: 0.45, w, h, text },
    ]);
    setNoteDraft('');
    setNoteModalOpen(false);
  };

  const startDragNote = (e: React.PointerEvent, id: string) => {
    e.stopPropagation();
    const rect = pageRect();
    const n = notes.find((x) => x.id === id);
    if (!rect || !n) return;
    const startX = e.clientX;
    const startY = e.clientY;
    const origin = { x: n.x, y: n.y };
    (e.target as Element).setPointerCapture(e.pointerId);
    const move = (ev: PointerEvent) => {
      const dx = (ev.clientX - startX) / rect.width;
      const dy = (ev.clientY - startY) / rect.height;
      setNotes((list) =>
        list.map((it) =>
          it.id === id ? { ...it, x: clamp(origin.x + dx, 0, 1 - it.w), y: clamp(origin.y + dy, 0, 1 - it.h) } : it,
        ),
      );
    };
    const up = () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  };

  /** Drag the corner to change a note's font size (its box height); the width re-fits to the text. */
  const startResizeNote = (e: React.PointerEvent, id: string) => {
    e.stopPropagation();
    const rect = pageRect();
    const n = notes.find((x) => x.id === id);
    if (!rect || !n) return;
    const ph = pageHeightPx || rect.height;
    const pw = width || rect.width;
    const startY = e.clientY;
    const startFontFrac = FONT_FILL * n.h;
    (e.target as Element).setPointerCapture(e.pointerId);
    const move = (ev: PointerEvent) => {
      const fontFrac = clamp(startFontFrac + (ev.clientY - startY) / ph, NOTE_FONT_FRAC_MIN, NOTE_FONT_FRAC_MAX);
      const h = fontFrac / FONT_FILL;
      const fontPx = fontFrac * ph;
      setNotes((list) =>
        list.map((it) => {
          if (it.id !== id) return it;
          const w = clamp((measureTextWidthPx(it.text, fontPx) * NOTE_WIDTH_PAD) / pw, 0.04, 1 - it.x);
          return { ...it, h: clamp(h, 0.01, 1 - it.y), w };
        }),
      );
    };
    const up = () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  };

  const removeNote = (id: string) => setNotes((list) => list.filter((n) => n.id !== id));

  const handleSign = () => {
    if (!signerName.trim()) {
      toast.error(t('aiagreements.sign.nameError'));
      return;
    }
    if (!signature || placements.length === 0) {
      toast.error(t('aiagreements.sign.placeFirst'));
      return;
    }
    sign.mutate(
      {
        signer_name: signerName.trim(),
        signature_png: signature.pngBase64,
        placements: placements.map(({ page: p, x, y, w, h }) => ({ page: p, x, y, w, h })),
        annotations: notes.map((n) => ({ text: n.text, page: n.page, x: n.x, y: n.y, w: n.w, h: n.h })),
      },
      { onSuccess: onSigned },
    );
  };

  // Memoize a fresh COPY of the bytes: react-pdf transfers the ArrayBuffer to the pdf.js worker (which
  // detaches it), so a new object each render (or reusing the cached buffer) triggers a re-post of a
  // detached buffer -> DataCloneError. A stable copy loads once and leaves the cached bytes intact.
  const file = useMemo(() => (pdf.data ? { data: pdf.data.slice() } : undefined), [pdf.data]);

  const pagePlacements = placements.filter((s) => s.page === page - 1);
  const pageNotes = notes.filter((n) => n.page === page - 1);

  return (
    <div className="space-y-6">
      <div>
        <Text className="leading-relaxed">{t('aiagreements.sign.intro')}</Text>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Button variant={signature ? 'secondary' : 'primary'} onClick={() => setModalOpen(true)}>
          {signature ? t('aiagreements.sign.changeSignature') : t('aiagreements.sign.addSignature')}
        </Button>
        <Button
          variant="secondary"
          onClick={() => {
            setNoteDraft('');
            setNoteModalOpen(true);
          }}
        >
          {t('aiagreements.sign.addText')}
        </Button>
        {signature && (
          <Text variant="muted" size="sm">
            {t('aiagreements.sign.placeHint')}
          </Text>
        )}
      </div>

      {/* the document. The page width is measured on the INNER unpadded element so the rendered page fits
          exactly inside the wrapper's padding and centres with equal gutters (measuring the padded box
          would size the page too wide, biasing it left). */}
      <div className="overflow-hidden rounded-2xl border border-ink/10 bg-ink/5 p-3 sm:p-5">
        <div ref={containerRef}>
        {pdf.isLoading ? (
          <div className="flex justify-center py-16">
            <Spinner />
          </div>
        ) : pdf.isError ? (
          <Text variant="muted" className="py-16 text-center">
            {t('aiagreements.sign.pdfError')}
          </Text>
        ) : (
          <Document
            file={file}
            onLoadSuccess={({ numPages: n }) => setNumPages(n)}
            loading={<Spinner />}
            error={<Text variant="muted">{t('aiagreements.sign.pdfError')}</Text>}
            noData={<Spinner />}
          >
            <div
              ref={pageWrapRef}
              onPointerDown={handlePlace}
              className="relative mx-auto"
              style={{ width, cursor: signature ? 'crosshair' : 'default', touchAction: 'none' }}
            >
              <Page
                pageNumber={page}
                width={width}
                renderTextLayer={false}
                renderAnnotationLayer={false}
                onRenderSuccess={measurePageHeight}
              />
              {signature &&
                pagePlacements.map((s) => (
                  <div
                    key={s.id}
                    onPointerDown={(e) => startDrag(e, s.id)}
                    className="absolute cursor-move rounded border border-dashed border-ink/50 bg-cream/40"
                    style={{
                      left: `${s.x * 100}%`,
                      top: `${s.y * 100}%`,
                      width: `${s.w * 100}%`,
                      height: `${s.h * 100}%`,
                    }}
                  >
                    <img
                      src={`data:image/png;base64,${signature.pngBase64}`}
                      alt=""
                      className="pointer-events-none h-full w-full object-contain"
                    />
                    <button
                      type="button"
                      aria-label={t('aiagreements.sign.removePlacement')}
                      onPointerDown={(e) => e.stopPropagation()}
                      onClick={(e) => {
                        e.stopPropagation();
                        removePlacement(s.id);
                      }}
                      className="absolute -right-2 -top-2 flex h-5 w-5 items-center justify-center rounded-full border border-ink/40 bg-cream text-xs leading-none text-ink shadow-soft"
                    >
                      ×
                    </button>
                    <span
                      onPointerDown={(e) => startResize(e, s.id)}
                      className="absolute -bottom-2 -right-2 h-5 w-5 cursor-se-resize rounded-full border border-ink/40 bg-cream shadow-soft"
                      aria-hidden
                    />
                  </div>
                ))}
              {pageNotes.map((n) => (
                <div
                  key={n.id}
                  onPointerDown={(e) => startDragNote(e, n.id)}
                  className="absolute cursor-move rounded border border-dashed border-ink/40 bg-cream/30"
                  style={{
                    left: `${n.x * 100}%`,
                    top: `${n.y * 100}%`,
                    width: `${n.w * 100}%`,
                    height: `${n.h * 100}%`,
                  }}
                >
                  <span
                    className="pointer-events-none flex h-full w-full items-center justify-start overflow-hidden whitespace-nowrap"
                    style={{
                      fontFamily: 'Helvetica, Arial, sans-serif',
                      fontSize: `${FONT_FILL * n.h * pageHeightPx}px`,
                      lineHeight: 1,
                      color: INK,
                    }}
                  >
                    {n.text}
                  </span>
                  <button
                    type="button"
                    aria-label={t('aiagreements.sign.removeNote')}
                    onPointerDown={(e) => e.stopPropagation()}
                    onClick={(e) => {
                      e.stopPropagation();
                      removeNote(n.id);
                    }}
                    className="absolute -right-2 -top-2 flex h-5 w-5 items-center justify-center rounded-full border border-ink/40 bg-cream text-xs leading-none text-ink shadow-soft"
                  >
                    ×
                  </button>
                  <span
                    onPointerDown={(e) => startResizeNote(e, n.id)}
                    className="absolute -bottom-2 -right-2 h-5 w-5 cursor-se-resize rounded-full border border-ink/40 bg-cream shadow-soft"
                    aria-hidden
                  />
                </div>
              ))}
            </div>
          </Document>
        )}

        {numPages > 1 && (
          <div className="mt-4 flex items-center justify-center gap-4">
            <Button variant="ghost" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              {t('aiagreements.sign.prev')}
            </Button>
            <Text size="sm" variant="muted">
              {t('aiagreements.sign.pageOf', { page, total: numPages })}
            </Text>
            <Button variant="ghost" size="sm" disabled={page >= numPages} onClick={() => setPage((p) => p + 1)}>
              {t('aiagreements.sign.next')}
            </Button>
          </div>
        )}
        </div>
      </div>

      {/* your name + sign */}
      <div className="space-y-3 border-t border-ink/10 pt-6">
        <Input
          id="ai-agreements-signer"
          label={t('aiagreements.sign.nameLabel')}
          value={signerName}
          onChange={(e) => setSignerName(e.target.value)}
          maxLength={120}
        />
        <div className="flex items-center gap-3">
          <Button
            onClick={handleSign}
            disabled={sign.isPending || !signature || placements.length === 0 || !signerName.trim()}
          >
            {sign.isPending ? t('aiagreements.sign.working') : t('aiagreements.sign.confirm')}
          </Button>
        </div>
        <Text variant="muted" size="sm" className="leading-relaxed">
          {t('aiagreements.sign.eidas')}
        </Text>
      </div>

      {modalOpen && (
        <SignatureModal
          defaultName={signerName}
          onUse={(result) => {
            setSignature(result);
            setPlacements((list) => {
              const pw = width || 1;
              const ph = pageHeightPx || width * 1.414;
              if (list.length > 0) {
                return list.map((s) => ({ ...s, h: clamp((s.w * pw) / result.aspect / ph, 0.01, 1 - s.y) }));
              }
              return [makePlacement(0.5, 0.5, result.aspect, pw, ph)];
            });
            setModalOpen(false);
            if (!signerName.trim()) setSignerName('');
          }}
          onClose={() => setModalOpen(false)}
        />
      )}

      {noteModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-ink/40 sm:items-center"
          role="dialog"
          aria-modal="true"
          aria-label={t('aiagreements.sign.addText')}
          onClick={() => setNoteModalOpen(false)}
        >
          <div
            className="w-full max-w-md rounded-t-2xl bg-cream p-6 shadow-soft sm:rounded-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <Heading as="h2" level={4}>
              {t('aiagreements.sign.addText')}
            </Heading>
            <Text variant="muted" size="sm" className="mt-2 leading-relaxed">
              {t('aiagreements.sign.textHint')}
            </Text>
            <div className="mt-4">
              <Input
                id="ai-agreements-note"
                value={noteDraft}
                onChange={(e) => setNoteDraft(e.target.value)}
                placeholder={t('aiagreements.sign.textPlaceholder')}
                maxLength={caps?.annotation_text_max}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') handleAddNote();
                }}
              />
            </div>
            <div className="mt-6 flex items-center justify-end gap-3">
              <Button variant="secondary" onClick={() => setNoteModalOpen(false)}>
                {t('aiagreements.sign.cancel')}
              </Button>
              <Button onClick={handleAddNote} disabled={!noteDraft.trim()}>
                {t('aiagreements.sign.addNote')}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}
