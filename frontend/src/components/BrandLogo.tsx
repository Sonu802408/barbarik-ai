import React from "react";

interface BrandLogoProps {
  compact?: boolean;
}

export const BrandLogo: React.FC<BrandLogoProps> = ({ compact = false }) => {
  return (
    <div className="flex items-center gap-3 select-none">
      <div className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-gold-500/40 bg-gradient-to-br from-obsidian-800 via-obsidian-900 to-obsidian-950 shadow-gold">
        <svg
          viewBox="0 0 36 36"
          className="h-6 w-6"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
        >
          <path
            d="M18 3L31 10.5V25.5L18 33L5 25.5V10.5L18 3Z"
            stroke="#D4AF37"
            strokeWidth="1.6"
          />
          <path
            d="M18 8L26.5 13V23L18 28L9.5 23V13L18 8Z"
            stroke="#00B4FF"
            strokeWidth="1.2"
            strokeOpacity="0.85"
          />
          <circle cx="18" cy="18" r="3.2" fill="#D4AF37" />
          <path
            d="M18 8V14.8M18 21.2V28M9.5 13L15.2 16.4M20.8 19.6L26.5 23M26.5 13L20.8 16.4M15.2 19.6L9.5 23"
            stroke="#22D3EE"
            strokeWidth="1.1"
            strokeLinecap="round"
          />
        </svg>
      </div>
      {!compact && (
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <span className="text-sm font-bold tracking-[0.16em] text-slate-100">
              BARBARIK
            </span>
            <span className="rounded bg-gold-500/15 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-gold-300 border border-gold-500/30">
              AI
            </span>
          </div>
          <p className="truncate text-[10px] tracking-wide text-slate-400">
            Gadget Engineering OS
          </p>
        </div>
      )}
    </div>
  );
};
