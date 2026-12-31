import type { ReactNode } from "react";

export function PageLayout({
  title,
  description,
  actions,
  children,
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="animate-appear mx-auto w-full max-w-[68rem] px-8 pt-8 pb-16 max-md:px-4 max-md:pt-6">
      <header className="mb-7 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h1 tabIndex={-1} className="text-xl font-semibold break-words">
            {title}
          </h1>
          {description && <div className="mt-1 max-w-[72ch] text-muted">{description}</div>}
        </div>
        {actions && <div className="flex flex-wrap gap-2 max-sm:w-full">{actions}</div>}
      </header>
      {children}
    </div>
  );
}
