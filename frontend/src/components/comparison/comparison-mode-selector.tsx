"use client";

import { COMPARISON_MODE_DESCRIPTIONS } from "@/lib/comparison/helpers";
import type { ComparisonMode } from "@/types/api/comparison";

interface ComparisonModeSelectorProps {
  mode: ComparisonMode;
  onChange: (nextMode: ComparisonMode) => void;
}

const MODES: ComparisonMode[] = ["full", "github", "leetcode", "activity"];

export function ComparisonModeSelector({ mode, onChange }: ComparisonModeSelectorProps) {
  return (
    <div style={{ display: "grid", gap: 8 }}>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }} role="radiogroup" aria-label="Comparison mode">
        {MODES.map((m) => {
          const info = COMPARISON_MODE_DESCRIPTIONS[m];
          const selected = mode === m;
          return (
            <button
              key={m}
              type="button"
              role="radio"
              aria-checked={selected}
              className={selected ? undefined : "btn-secondary"}
              onClick={() => onChange(m)}
            >
              {info.label}
            </button>
          );
        })}
      </div>
      <p className="muted" style={{ margin: 0, fontSize: 12 }}>
        {COMPARISON_MODE_DESCRIPTIONS[mode].description}
      </p>
    </div>
  );
}
