import React from "react";
import { PROJECT_STATUS_META } from "../lib/constants";
import type { ProjectStatus } from "../types";

export const StatusBadge: React.FC<{ status: ProjectStatus }> = ({ status }) => {
  const meta = PROJECT_STATUS_META[status] || PROJECT_STATUS_META.concept;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${meta.colorClass}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${meta.dotClass}`} />
      {meta.label}
    </span>
  );
};
