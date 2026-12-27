/** @fileoverview The run form, rendered generically from the product's input_schema fields.
 *
 * A controlled form (one entry per field) keeps the registry-as-data UX dead simple; the backend is the
 * authoritative validator. Labels + select options come from i18n (products.fields.* / products.platform.*).
 */
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, Select, Text, Textarea } from '@/shared/components/ui';
import type { ProductField } from '../schemas/products';

function initialValues(fields: ProductField[]): Record<string, string> {
  return Object.fromEntries(
    fields.map((f) => [f.name, f.type === 'select' ? f.options?.[0] ?? '' : '']),
  );
}

export function RunForm({
  fields,
  onSubmit,
  isPending,
}: {
  fields: ProductField[];
  onSubmit: (input: Record<string, string>) => void;
  isPending: boolean;
}) {
  const { t } = useTranslation();
  const [values, setValues] = useState<Record<string, string>>(() => initialValues(fields));
  const [touched, setTouched] = useState(false);

  const missing = useMemo(
    () => fields.filter((f) => f.required && !(values[f.name] ?? '').trim()).map((f) => f.name),
    [fields, values],
  );

  const set = (name: string, value: string) => setValues((v) => ({ ...v, [name]: value }));

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (missing.length > 0) return;
    onSubmit(values);
  };

  return (
    <form onSubmit={handleSubmit} className="mt-8 space-y-5">
      {fields.map((field) => {
        const label = t(`products.fields.${field.name}`);
        const showError = touched && missing.includes(field.name);
        if (field.type === 'select') {
          return (
            <Select
              key={field.name}
              id={field.name}
              label={label}
              value={values[field.name] ?? ''}
              onChange={(v) => set(field.name, v)}
              options={(field.options ?? []).map((opt) => ({
                value: opt,
                label: t(`products.platform.${opt}`, opt),
              }))}
            />
          );
        }
        return (
          <Textarea
            key={field.name}
            id={field.name}
            label={label}
            rows={field.type === 'textarea' ? 5 : 2}
            maxLength={field.max}
            placeholder={t('products.run.placeholder')}
            error={showError ? t('products.run.error') : undefined}
            value={values[field.name] ?? ''}
            onChange={(e) => set(field.name, e.target.value)}
          />
        );
      })}
      <Button type="submit" size="lg" disabled={isPending}>
        {isPending ? t('products.run.running') : t('products.run.submit')}
      </Button>
      {isPending && (
        <Text variant="muted" size="sm">
          {t('products.run.wait')}
        </Text>
      )}
    </form>
  );
}
