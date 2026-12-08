import {
  Beaker,
  Boxes,
  ChartScatter,
  FlaskConical,
  LayoutDashboard,
  Library,
  MessagesSquare,
  Settings,
  SlidersHorizontal,
  MessageSquareText,
  Workflow,
  type LucideIcon,
} from "lucide-react";

export type NavItem = {
  label: string;
  href: string;
  icon: LucideIcon;
  /** Ticket that delivers the screen. A delivering ticket flips `enabled`; nothing else changes. */
  ticket: string;
  enabled: boolean;
  /** Another path prefix that keeps this item highlighted (Documents screens live under Knowledge Bases). */
  alsoActive?: string;
  /** Nests this item under the item with this href. */
  parent?: string;
};

export const navItems: readonly NavItem[] = [
  { label: "Overview", href: "/overview", icon: LayoutDashboard, ticket: "T12", enabled: true },
  { label: "Chat Playground", href: "/chat", icon: MessagesSquare, ticket: "T15", enabled: true },
  { label: "Knowledge Bases", href: "/knowledge-bases", icon: Library, ticket: "T03", enabled: true, alsoActive: "/documents" },
  { label: "Pipeline Explorer", href: "/pipeline", icon: Workflow, ticket: "T07", enabled: true },
  { label: "Pipeline Configuration", href: "/configuration", icon: SlidersHorizontal, ticket: "T06", enabled: true, parent: "/pipeline" },
  { label: "Prompt Studio", href: "/prompts", icon: MessageSquareText, ticket: "T05", enabled: true },
  { label: "Vector Explorer", href: "/vectors", icon: ChartScatter, ticket: "T13", enabled: true },
  { label: "Evaluations", href: "/evaluations", icon: FlaskConical, ticket: "T16", enabled: true },
  { label: "Experiments", href: "/experiments", icon: Beaker, ticket: "T17", enabled: true },
  { label: "Embeddings", href: "/embeddings", icon: Boxes, ticket: "LE2", enabled: true },
  { label: "Settings", href: "/settings", icon: Settings, ticket: "T02", enabled: true },
];

/** The landing screen: the first item a ticket has delivered. */
export const [homeItem] = navItems.filter((item) => item.enabled);

/** The one place nav hrefs are built: keeps the selected knowledge base (`?kb=`) and any params already on the href. */
export function hrefWithKb(href: string, kbId: string | null) {
  if (!kbId) return href;
  const [path, query] = href.split("?");
  const params = new URLSearchParams(query);
  params.set("kb", kbId);
  return `${path}?${params}`;
}
