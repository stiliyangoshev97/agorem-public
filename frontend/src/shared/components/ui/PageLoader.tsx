/** @fileoverview PageLoader — a calm centred spinner for route-level Suspense fallbacks. */
import { Spinner } from './Spinner';

export function PageLoader() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <Spinner />
    </div>
  );
}
