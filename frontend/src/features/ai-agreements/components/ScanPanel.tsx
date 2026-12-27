/** @fileoverview Step one: scan. One PDF upload (the only input) plus Turnstile, then a single charged
 * "Scan this contract" action reads it. Upload and read are folded into one call: the file is verified
 * before the charge, so a bad file is refused with a calm reason and nothing is charged. */
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, FileField } from '@/shared/components/ui';
import { WorkingState } from '@/shared/components/motion';
import { useTurnstile } from '@/shared/components/turnstile/useTurnstile';
import { RunCostLine } from '@/features/credits/components/RunCostLine';
import type { ScanResponse } from '../schemas/aiAgreements';
import { useScan } from '../hooks/useAiAgreements';

export function ScanPanel({
  costCredits,
  onResult,
  onGate,
}: {
  costCredits: number;
  onResult?: (res: ScanResponse) => void;
  onGate?: () => void;
}) {
  const { t } = useTranslation();
  const turnstile = useTurnstile('ai_agreements');
  const scan = useScan();
  const [file, setFile] = useState<File | null>(null);

  const handleScan = async () => {
    if (onGate) {
      onGate(); // logged-out preview: the surface is visible, but using it routes to sign-in
      return;
    }
    if (!file) {
      toast.error(t('aiagreements.scan.empty'));
      return;
    }
    if (file.size === 0) {
      toast.error(t('aiagreements.upload.errors.empty_file'));
      return;
    }
    // Wait for the invisible bot check; reading `token` here would send null before the widget solved.
    // The refusal is pre-charge, so no credit was ever at risk, but the owner saw a bare 403.
    const turnstileToken = await turnstile.getToken();
    if (turnstile.enabled && !turnstileToken) {
      toast.error(t('common.botCheck.unavailable'));
      return;
    }
    scan.mutate(
      { file, turnstileToken },
      {
        onSuccess: (res) => {
          if (res.status === 'failed') toast.error(t('aiagreements.scan.failed'));
          onResult?.(res);
        },
        onSettled: () => turnstile.reset(),
      },
    );
  };

  if (scan.isPending) {
    return (
      <WorkingState
        steps={[
          t('aiagreements.scan.steps.reading'),
          t('aiagreements.scan.steps.checking'),
          t('aiagreements.scan.steps.writing'),
        ]}
        expectedSeconds={300}
      />
    );
  }

  return (
    <div className="space-y-6">
      <FileField
        id="ai-agreements-upload"
        hint={t('aiagreements.scan.dropHint')}
        selectedName={file ? file.name : null}
        onSelect={setFile}
      />

      {!onGate && turnstile.widget}

      <Button className="w-full" size="lg" onClick={handleScan} disabled={turnstile.solving || (!onGate && !file)}>
        {t('aiagreements.scan.cta')}
      </Button>

      <RunCostLine className="text-center">
        {t('aiagreements.scan.costLine', { count: costCredits })}
      </RunCostLine>
    </div>
  );
}
