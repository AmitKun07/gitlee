import type { ReactNode } from "react";

export function TechnicalTable({
  children,
  ariaLabel,
}: {
  children: ReactNode;
  ariaLabel?: string;
}) {
  return (
    <div className="table-wrap">
      <table className="data-table" aria-label={ariaLabel}>
        {children}
      </table>
    </div>
  );
}
