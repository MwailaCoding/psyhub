export interface PublicNavSubItem {
  label: string;
  href: string;
  description?: string;
}

export interface PublicNavItem {
  id: string;
  label: string;
  href: string;
  matchPrefix?: boolean;
  subItems?: readonly PublicNavSubItem[];
}

export interface PublicFooterLink {
  label: string;
  href: string;
}

export interface PublicFooterColumn {
  title: string;
  links: readonly PublicFooterLink[];
}

/**
 * Canonical 8-link Public Website Header Navigation (PUBLIC_WEBSITE_ROUTE_MAP.md §3.1).
 */
export const PUBLIC_NAV_ITEMS: readonly PublicNavItem[] = [
  { id: "home", label: "Home", href: "/", matchPrefix: false },
  { id: "about", label: "About", href: "/about", matchPrefix: true },
  {
    id: "services",
    label: "Services",
    href: "/services",
    matchPrefix: true,
    subItems: [
      {
        label: "Services Overview",
        href: "/services",
        description: "Explore how PsychHub connects support and learning.",
      },
      {
        label: "Professional Support",
        href: "/services#professional-support",
        description: "Connect with verified mental wellness professionals.",
      },
      {
        label: "Learning & Growth",
        href: "/services#learning-growth",
        description: "Self-paced mental wellness programmes and resources.",
      },
    ],
  },
  {
    id: "professionals",
    label: "Find a Professional",
    href: "/professionals",
    matchPrefix: true,
  },
  {
    id: "programmes",
    label: "Programmes",
    href: "/programmes",
    matchPrefix: true,
  },
  {
    id: "how-it-works",
    label: "How It Works",
    href: "/how-it-works",
    matchPrefix: true,
  },
  { id: "faqs", label: "FAQs", href: "/faqs", matchPrefix: true },
  { id: "contact", label: "Contact", href: "/contact", matchPrefix: true },
] as const;

export const PUBLIC_AUTH_LINKS = {
  signIn: { label: "Sign In", href: "/login" },
  createAccount: { label: "Create Account", href: "/register" },
} as const;

/**
 * Canonical 4-column Public Footer Navigation (PUBLIC_WEBSITE_ROUTE_MAP.md §3.3, CONFLICT-12).
 * Zero dead social icons, zero dead Help Centre links.
 */
export const PUBLIC_FOOTER_COLUMNS: readonly PublicFooterColumn[] = [
  {
    title: "Explore",
    links: [
      { label: "Home", href: "/" },
      { label: "About PsychHub", href: "/about" },
      { label: "Services", href: "/services" },
      { label: "Find a Professional", href: "/professionals" },
      { label: "Programmes", href: "/programmes" },
    ],
  },
  {
    title: "Platform",
    links: [
      { label: "How It Works", href: "/how-it-works" },
      { label: "FAQs", href: "/faqs" },
      { label: "Create Account", href: "/register" },
      { label: "Sign In", href: "/login" },
    ],
  },
  {
    title: "Support",
    links: [
      { label: "Contact Us", href: "/contact" },
      { label: "FAQs & Help", href: "/faqs" },
    ],
  },
  {
    title: "Legal",
    links: [
      { label: "Privacy Notice", href: "/privacy" },
      { label: "Terms & Policies", href: "/terms" },
    ],
  },
] as const;

export function isPublicNavItemActive(
  pathname: string,
  href: string,
  matchPrefix = true,
): boolean {
  const normalizedPath = pathname === "" ? "/" : pathname;
  if (href === "/") {
    return normalizedPath === "/";
  }
  if (!matchPrefix) {
    return normalizedPath === href;
  }
  return normalizedPath === href || normalizedPath.startsWith(`${href}/`);
}
