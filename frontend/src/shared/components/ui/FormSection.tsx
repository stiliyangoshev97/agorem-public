/** FormSection — a consistent working-form group: an optional titled head, a calm field stack, and an optional footer (one primary action). Keeps every form on one rhythm instead of a Card plus guessed spacing. */
import type { ReactNode } from 'react';
import { cn } from '@/shared/lib/cn';
import { Heading } from './Heading';
import { Text } from './Text';

export function FormSection({
  title,
  description,
  children,
  footer,
  className,
}: {
  title?: string;
  description?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn('space-y-6', className)}>
      {(title || description) && (
        <div>
          {title && (
            <Heading as="h3" level={4}>
              {title}
            </Heading>
          )}
          {description && (
            <Text variant="muted" className="mt-2 leading-relaxed">
              {description}
            </Text>
          )}
        </div>
      )}
      <div className="space-y-5">{children}</div>
      {footer && <div className="pt-1">{footer}</div>}
    </div>
  );
}
