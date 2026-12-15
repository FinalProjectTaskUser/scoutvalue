import type { Status } from "../api/types";
import { STATUS_KA } from "../lib/labels";

const STYLE: Record<Status, { cls: string; icon: JSX.Element }> = {
  undervalued: {
    cls: "bg-under-soft text-under",
    icon: <path d="M5 1.5 9 7.5H1z" fill="currentColor" />,
  },
  fair: {
    cls: "bg-fair-soft text-fair",
    icon: <path d="M1.5 3.5h7M1.5 6.5h7" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />,
  },
  overvalued: {
    cls: "bg-over-soft text-over",
    icon: <path d="M5 8.5 9 2.5H1z" fill="currentColor" />,
  },
};

export function StatusBadge({ status, size = "md", wrap = false }: { status?: Status | null; size?: "sm" | "md"; wrap?: boolean }) {
  if (!status || !STYLE[status]) return <span className="text-ink-3">—</span>;
  const s = STYLE[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full font-medium ${wrap ? "" : "whitespace-nowrap"} ${s.cls} ${
        size === "sm" ? "text-[12px] px-2 py-0.5" : "text-[13px] px-2.5 py-1"
      }`}
    >
      <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
        {s.icon}
      </svg>
      {STATUS_KA[status]}
    </span>
  );
}
