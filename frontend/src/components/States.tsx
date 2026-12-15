import type { ReactNode } from "react";
import { ApiError, USE_MOCKS } from "../api/client";

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`skeleton ${className}`} aria-hidden="true" />;
}

export function LoadingBlock({ rows = 6, label = "იტვირთება…" }: { rows?: number; label?: string }) {
  return (
    <div role="status" aria-live="polite" className="space-y-3 p-4">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className="h-9 w-full" />
      ))}
    </div>
  );
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center text-center px-6 py-14">
      <svg width="72" height="48" viewBox="0 0 72 48" aria-hidden="true" className="mb-4 text-line-strong">
        <rect x="1" y="1" width="70" height="46" rx="3" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <line x1="36" y1="1" x2="36" y2="47" stroke="currentColor" strokeWidth="1.5" />
        <circle cx="36" cy="24" r="8" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <rect x="1" y="14" width="9" height="20" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <rect x="62" y="14" width="9" height="20" fill="none" stroke="currentColor" strokeWidth="1.5" />
      </svg>
      <p className="text-[16px] font-semibold text-ink">{title}</p>
      {children && <div className="hint mt-1 max-w-md">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry, notFoundText }: { error: ApiError | null; onRetry?: () => void; notFoundText?: string }) {
  if (!error) return null;
  let title = "მონაცემების ჩატვირთვა ვერ მოხერხდა";
  let body: ReactNode = error.message;
  if (error.kind === "network") {
    title = "სერვერთან კავშირი ვერ დამყარდა";
    body = (
      <>
        Backend არ პასუხობს მისამართზე <code className="px-1 rounded bg-fair-soft">/api/v1</code>. დარწმუნდით, რომ სერვერი
        გაშვებულია (<code className="px-1 rounded bg-fair-soft">uvicorn app.main:app --port 8000</code>){USE_MOCKS ? "" : " ან ჩართეთ სადემონსტრაციო რეჟიმი: VITE_USE_MOCKS=1"}.
      </>
    );
  } else if (error.status === 404) {
    title = notFoundText ?? error.message ?? "ჩანაწერი ვერ მოიძებნა";
    body = "შესაძლოა ბმული მოძველებულია ან ფეხბურთელი ბაზიდან წაიშალა.";
  }
  return (
    <div role="alert" className="flex flex-col items-center text-center px-6 py-14">
      <div className="w-11 h-11 rounded-full bg-over-soft text-over flex items-center justify-center mb-3" aria-hidden="true">
        <svg width="20" height="20" viewBox="0 0 20 20">
          <path d="M10 5v6M10 14.5v.5" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
        </svg>
      </div>
      <p className="text-[16px] font-semibold text-ink">{title}</p>
      <p className="hint mt-1 max-w-lg">{body}</p>
      {onRetry && error.status !== 404 && (
        <button className="btn-outline mt-4" onClick={onRetry}>
          ხელახლა ცდა
        </button>
      )}
    </div>
  );
}
