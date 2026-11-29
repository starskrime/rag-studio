"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { navItems } from "@/lib/nav";
import { cn } from "@/lib/utils";

export function NavList({ collapsed, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  const pathname = usePathname();

  return (
    <ul className="flex flex-col gap-1">
      {navItems.map(({ label, href, icon: Icon, ticket, enabled }) => {
        const active = enabled && pathname.startsWith(href);
        const className = cn(
          "flex h-8 w-full items-center gap-3 rounded-md px-3 text-left text-body",
          collapsed && "justify-center px-0",
          active ? "bg-nav-active text-on-nav-active" : "text-fg-2",
          enabled ? "hover:bg-raised hover:text-fg" : "cursor-not-allowed text-fg-muted",
        );
        const content = (
          <>
            <Icon className="size-4 shrink-0" aria-hidden />
            {!collapsed && <span className="flex-1 truncate">{label}</span>}
            {!collapsed && !enabled && (
              <span className="rounded-sm bg-raised px-1 font-mono text-[10px] text-fg-muted">{ticket}</span>
            )}
          </>
        );
        const accessibleName = collapsed ? { "aria-label": label } : {};
        const item = enabled ? (
          <Link
            href={href}
            aria-current={active ? "page" : undefined}
            onClick={onNavigate}
            className={className}
            {...accessibleName}
          >
            {content}
          </Link>
        ) : (
          <button type="button" aria-disabled="true" className={className} {...accessibleName}>
            {content}
          </button>
        );
        const tip = enabled ? label : `${collapsed ? `${label}: d` : "D"}elivered in ${ticket}`;

        return (
          <li key={href}>
            {collapsed || !enabled ? (
              <Tooltip>
                <TooltipTrigger asChild>{item}</TooltipTrigger>
                <TooltipContent side="right">{tip}</TooltipContent>
              </Tooltip>
            ) : (
              item
            )}
          </li>
        );
      })}
    </ul>
  );
}
