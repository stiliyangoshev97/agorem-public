/** @fileoverview LoadMore — a calm, centered control to reveal the next page of a list. Quiet by design
 * (a ghost button, never a primary), with a small spinner while the next page loads. The label is passed
 * in (i18n). Used by the account ledger and the Understand and Sign document lists. */
import { Button } from './Button';
import { Spinner } from './Spinner';

export function LoadMore({
  onClick,
  loading,
  label,
}: {
  onClick: () => void;
  loading: boolean;
  label: string;
}) {
  return (
    <div className="mt-6 flex justify-center">
      <Button variant="ghost" size="sm" onClick={onClick} disabled={loading} aria-busy={loading}>
        {loading ? <Spinner size="sm" /> : label}
      </Button>
    </div>
  );
}
