/** Markdown — renders trusted agent markdown (the diagnostic report) in the brand's type.
 *
 * Security: react-markdown + remark-gfm only. NO rehype-raw, so any raw HTML in the source is inert.
 * The renderer maps elements to Agorem's serif/sans tokens; links are not auto-followed targets.
 */
import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { cn } from '@/shared/lib/cn';

const components: Components = {
  h1: ({ children }) => <h2 className="font-serif text-3xl text-ink leading-tight mt-8 mb-3">{children}</h2>,
  h2: ({ children }) => <h3 className="font-serif text-2xl text-ink leading-snug mt-7 mb-3">{children}</h3>,
  h3: ({ children }) => <h4 className="font-serif text-xl text-ink leading-snug mt-6 mb-2">{children}</h4>,
  p: ({ children }) => <p className="font-sans text-ink/90 leading-relaxed mb-4">{children}</p>,
  strong: ({ children }) => <strong className="font-semibold text-ink">{children}</strong>,
  em: ({ children }) => <em className="italic">{children}</em>,
  ul: ({ children }) => <ul className="list-disc pl-5 mb-4 space-y-1.5 font-sans text-ink/90">{children}</ul>,
  ol: ({ children }) => <ol className="list-decimal pl-5 mb-4 space-y-1.5 font-sans text-ink/90">{children}</ol>,
  li: ({ children }) => <li className="leading-relaxed">{children}</li>,
  a: ({ children }) => <span className="underline underline-offset-2">{children}</span>,
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 border-ink/20 pl-4 italic text-ink/80 my-4">{children}</blockquote>
  ),
};

export function Markdown({
  children,
  className,
  variant = 'default',
}: {
  children: string;
  className?: string;
  variant?: 'default' | 'document';
}) {
  return (
    <div className={cn('break-words font-sans', variant === 'document' && 'leading-relaxed [&>*:first-child]:mt-0', className)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {children}
      </ReactMarkdown>
    </div>
  );
}
