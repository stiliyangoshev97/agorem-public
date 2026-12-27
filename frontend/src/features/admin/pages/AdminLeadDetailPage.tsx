/** @fileoverview Operator deep link to a single diagnostic by its session reference. The flagged-alert
 * email names a session reference; this opens that exact diagnostic via the existing detail endpoint, so
 * the alert always leads somewhere the operator can act on. Internal English chrome. */
import { Link, useParams } from 'react-router-dom';
import { PageHeader, Text } from '@/shared/components/ui';
import { DiagnosticDetail } from './AdminLeadsPage';

export function AdminLeadDetailPage() {
  const { sessionId = '' } = useParams();
  return (
    <div>
      <Link
        to="/admin/leads"
        className="text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
      >
        Back to leads
      </Link>
      <PageHeader
        className="mt-5"
        eyebrow="Pipeline"
        title="Diagnostic"
        level={2}
        lede="Opened by its reference. The full business picture, transcript, and the report are below."
      />
      <div className="mt-8 max-w-3xl">
        {sessionId ? (
          <DiagnosticDetail sessionId={sessionId} />
        ) : (
          <Text variant="muted">No diagnostic reference.</Text>
        )}
      </div>
    </div>
  );
}
