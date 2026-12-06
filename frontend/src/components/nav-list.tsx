"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { hrefWithKb, navItems } from "@/lib/nav";
import { cn } from "@/lib/utils";

// The shell's aside is a `group/rail`: below 1280 it is always an icon rail, so those items drop labels via CSS.
// Elsewhere (the Sheet) labels always show; `collapsed` is the 1280+ user choice.
export function NavList({
  collapsed,
  tooltips = true,
  onNavigate,
}: {
  collapsed?: boolean;
  tooltips?: boolean;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  const kbId = useSearchParams().get("kb");

  return (
    <ul className="flex flex-col gap-1">
      {navItems.map(({ label, href, icon: Icon, ticket, enabled, alsoActive, parent }) => {
        const active = enabled && [href, alsoActive].some((prefix) => prefix && pathname.startsWith(prefix));
        const className = cn(
          "flex h-8 w-full items-center gap-3 rounded-full px-3 text-left text-body font-medium tracking-[0.1px] max-md:h-10 max-xl:group-data-rail/rail:justify-center max-xl:group-data-rail/rail:px-0",
          collapsed && "justify-center px-0",
          parent && !collapsed && "pl-9",
          active ? "bg-nav-active text-on-nav-active" : "text-fg-2",
          enabled ? "state-layer" : "cursor-not-allowed text-fg-muted",
        );
        const content = (
          <>
            <Icon className="size-4 shrink-0" aria-hidden />
            {!collapsed && <span className="flex-1 truncate max-xl:group-data-rail/rail:hidden">{label}</span>}
            {!collapsed && !enabled && (
              <span className="rounded-sm bg-raised px-1 font-mono text-[10px] text-fg-muted max-xl:group-data-rail/rail:hidden">
                {ticket}
              </span>
            )}
          </>
        );
        const item = enabled ? (
          <Link
            href={hrefWithKb(href, kbId)}
            aria-current={active ? "page" : undefined}
            onClick={onNavigate}
            className={className}
            aria-label={label}
          >
            {content}
          </Link>
        ) : (
          <button type="button" aria-disabled="true" className={className} aria-label={label}>
            {content}
          </button>
        );
        const tip = enabled ? label : `${label}: delivered in ${ticket}`;

        return (
          <li key={href}>
            {tooltips ? (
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
