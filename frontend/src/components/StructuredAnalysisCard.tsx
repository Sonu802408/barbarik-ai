import React, { useState } from "react";
import { ChevronDown, ChevronRight, Layers } from "lucide-react";

const STAGE_LABELS: Array<[string, string]> = [
  ["idea_understanding", "1. Idea Understanding"],
  ["problem_definition", "2. Problem Definition"],
  ["main_objectives", "3. Main Objectives"],
  ["functional_requirements", "4. Functional Requirements"],
  ["technical_requirements", "5. Technical Requirements"],
  ["required_engineering_domains", "6. Required Engineering Domains"],
  ["possible_technologies", "7. Possible Technologies"],
  ["preliminary_component_categories", "8. Preliminary Component Categories"],
  ["feasibility_assessment", "9. Feasibility Assessment"],
  ["risks_and_limitations", "10. Risks & Limitations"],
  ["estimated_complexity", "11. Estimated Complexity"],
  ["proposed_development_stages", "12. Proposed Development Stages"],
];

export const StructuredAnalysisCard: React.FC<{ data: Record<string, unknown> }> = ({ data }) => {
  const [expanded, setExpanded] = useState(true);
  const hasStages = STAGE_LABELS.some(([key]) => Boolean(data[key]));
  if (!hasStages) return null;

  return (
    <div className="mt-3 rounded-xl border border-gold-500/30 bg-obsidian-900/90 p-3">
      <button
        type="button"
        onClick={() => setExpanded((e) => !e)}
        className="flex w-full items-center justify-between text-left text-xs font-semibold text-gold-300"
      >
        <span className="flex items-center gap-1.5">
          <Layers className="h-3.5 w-3.5" />
          12-Stage Engineering Reasoning Matrix
        </span>
        {expanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
      </button>

      {expanded && (
        <div className="mt-3 grid gap-2.5 sm:grid-cols-2">
          {STAGE_LABELS.map(([key, label]) => {
            const val = data[key];
            if (!val) return null;
            return (
              <div
                key={key}
                className="rounded-lg border border-slate-800/90 bg-obsidian-950/90 p-2.5 text-[11px]"
              >
                <div className="font-semibold text-electric-300">{label}</div>
                {Array.isArray(val) ? (
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-slate-300">
                    {val.map((item, idx) => (
                      <li key={idx}>{String(item)}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1 text-slate-300">{String(val)}</p>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
