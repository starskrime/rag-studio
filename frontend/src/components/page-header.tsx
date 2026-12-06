import Link from "next/link";
import type { ReactNode } from "react";

export function PageHeader({
  trail,
  title,
  subtitle,
  actions,
}: {
  trail?: { label: string; href?: string }[];
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0 flex-1 max-md:basis-full">
        {trail && (
        <nav aria-label="Breadcrumb">
          <ol className="flex min-w-0 items-center gap-1.5 text-meta text-fg-muted">
            {trail.map((segment, index) => (
              <li key={index} className="flex min-w-0 items-center gap-1.5">
                {index > 0 && <span aria-hidden="true">/</span>}
                {segment.href ? (
                  <Link href={segment.href} title={segment.label} className="truncate hover:text-fg">
                    {segment.label}
                  </Link>
                ) : (
                  <span title={segment.label} className="truncate">
                    {segment.label}
                  </span>
                )}
              </li>
            ))}
          </ol>
        </nav>
        )}
        <h1 className="mt-1 truncate text-title font-bold" title={title}>
          {title}
        </h1>
        {subtitle && <p className="mt-0.5 truncate text-fg-2">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 md:shrink-0">{actions}</div>}
    </header>
  );
}
