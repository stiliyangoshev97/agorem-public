/** @fileoverview After signing: one calm choice. Download the signed PDF, or email it to up to ten people
 * one time (plain delivery; recipients do not sign through Agorem). Once sent, the form gives way to a quiet
 * confirmation, since a document can be sent only once. Then scan another contract. */
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, Card, Heading, Text } from '@/shared/components/ui';
import { downloadCredentialedFile } from '@/shared/api/download';
import { UNDERSTAND_AND_SIGN_PATH } from '@/shared/lib/products';
import { SendForm } from './SendForm';

export function DonePanel({ agreementId, downloadUrl }: { agreementId: string; downloadUrl: string | null }) {
  const { t } = useTranslation();
  const [sent, setSent] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const run = async (path: string, filename: string) => {
    if (downloading) return;
    setDownloading(true);
    try {
      await downloadCredentialedFile(path, filename);
    } catch {
      toast.error(t('aiagreements.done.downloadError'));
    } finally {
      setDownloading(false);
    }
  };

  const download = () => {
    if (downloadUrl) void run(downloadUrl, 'agreement.pdf');
  };

  const downloadCertificate = () => {
    if (agreementId) void run(`/api/agreements/${agreementId}/certificate`, 'signature-record.pdf');
  };

  return (
    <div className="space-y-8">
      <div>
        <Heading as="h2" level={3}>
          {t('aiagreements.done.title')}
        </Heading>
        <Text className="mt-3 leading-relaxed">{t('aiagreements.done.intro')}</Text>
      </div>

      <div className="flex flex-wrap gap-3">
        <Button onClick={download} disabled={!downloadUrl || downloading}>
          {t('aiagreements.done.download')}
        </Button>
        <Button variant="secondary" onClick={downloadCertificate} disabled={!agreementId || downloading}>
          {t('aiagreements.done.certificate')}
        </Button>
      </div>

      <Card padding="lg" className="shadow-soft">
        <Heading as="h3" level={4}>
          {t('aiagreements.done.sendTitle')}
        </Heading>
        {sent ? (
          <Text className="mt-3 leading-relaxed">{t('aiagreements.done.sent')}</Text>
        ) : (
          <>
            <Text variant="muted" size="sm" className="mt-2 leading-relaxed">
              {t('aiagreements.done.sendIntro')}
            </Text>
            <div className="mt-5">
              <SendForm agreementId={agreementId} onSent={() => setSent(true)} />
            </div>
          </>
        )}
      </Card>

      <div className="border-t border-ink/10 pt-6">
        <Link to={UNDERSTAND_AND_SIGN_PATH} className="text-sm text-muted underline-offset-4 hover:text-ink hover:underline">
          {t('aiagreements.done.again')}
        </Link>
      </div>
    </div>
  );
}
