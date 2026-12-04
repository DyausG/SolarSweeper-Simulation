import type { ReactNode } from "react";

interface PageHeaderProps {
  description: string;
  actions?: ReactNode;
}

export function PageHeader({ description, actions }: PageHeaderProps) {
  return (
    <div className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
      <p className="max-w-3xl text-sm text-slate-600">{description}</p>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}
