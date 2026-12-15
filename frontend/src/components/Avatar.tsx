import { useState } from "react";
import { initials } from "../lib/format";

const TONES = ["#114636", "#2B4C7E", "#6B3F1D", "#4A3B73", "#1F5F63", "#5A4A12"];

export function Avatar({ name, src, size = 40 }: { name: string; src?: string | null; size?: number }) {
  const [broken, setBroken] = useState(false);
  const tone = TONES[[...name].reduce((s, c) => s + c.charCodeAt(0), 0) % TONES.length];
  if (src && !broken) {
    return (
      <img
        src={src}
        alt=""
        width={size}
        height={size}
        loading="lazy"
        onError={() => setBroken(true)}
        className="rounded-full object-cover bg-fair-soft shrink-0"
        style={{ width: size, height: size }}
      />
    );
  }
  return (
    <span
      aria-hidden="true"
      className="inline-flex items-center justify-center rounded-full text-white font-semibold shrink-0 select-none"
      style={{ width: size, height: size, background: tone, fontSize: size * 0.36, fontStretch: "85%" }}
    >
      {initials(name)}
    </span>
  );
}
