/** @fileoverview The consent block shown wherever an account is born or completed (login name step, the
 * diagnostic verify step, the profile modal): one required Terms + Privacy tick (linking to the legal
 * pages, opened in a new tab so the flow is not lost) and an optional, default-off marketing opt-in. */
import { Trans, useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { Checkbox, Text } from '@/shared/components/ui';

export function ConsentFields({
  terms,
  onTerms,
  marketing,
  onMarketing,
  error,
}: {
  terms: boolean;
  onTerms: (v: boolean) => void;
  marketing: boolean;
  onMarketing: (v: boolean) => void;
  error?: boolean;
}) {
  const { t } = useTranslation();
  const linkClass = 'underline underline-offset-2 hover:text-ink';
  return (
    <div className="space-y-3 text-left">
      <Checkbox
        checked={terms}
        onChange={onTerms}
        label={
          <Trans
            i18nKey="consent.terms"
            components={{
              terms: <Link to="/legal/terms" target="_blank" rel="noopener noreferrer" className={linkClass} />,
              privacy: (
                <Link to="/legal/privacy" target="_blank" rel="noopener noreferrer" className={linkClass} />
              ),
            }}
          />
        }
      />
      {error && (
        <Text size="sm" className="text-error">
          {t('consent.required')}
        </Text>
      )}
      <Checkbox checked={marketing} onChange={onMarketing} label={t('consent.marketing')} />
    </div>
  );
}
