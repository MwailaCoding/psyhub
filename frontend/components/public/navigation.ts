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
  extraMatchPrefixes?: readonly string[];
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
 * Minimalist 4-item Public Website Header Navigation.
 * Groups secondary editorial and support routes cleanly under `Services` and `Support`
 * while keeping full navigation in `PUBLIC_FOOTER_COLUMNS`.
 */
export const PUBLIC_NAV_ITEMS: readonly PublicNavItem[] = [
  {
    id: "professionals",
    label: "Professionals",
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
    id: "services",
    label: "Services",
    href: "/services",
    matchPrefix: true,
    extraMatchPrefixes: ["/about", "/how-it-works"],
    subItems: [
      {
        label: "Services Overview",
        href: "/services",
        description: "See both support and learning pathways together.",
      },
      {
        label: "One-to-One Care",
        href: "/services#professional-support",
        description: "Find and book private online sessions with practitioners.",
      },
      {
        label: "Self-Guided Programmes",
        href: "/services#learning-growth",
        description: "Explore self-paced learning modules built for everyday life.",
      },
      {
        label: "About PsychHub",
        href: "/about",
        description: "Our purpose and approach to privacy, clarity, and care.",
      },
      {
        label: "How It Works",
        href: "/how-it-works",
        description: "Quick overview of pathways and age eligibility.",
      },
    ],
  },
  {
    id: "support",
    label: "Support",
    href: "/faqs",
    matchPrefix: true,
    extraMatchPrefixes: ["/contact"],
    subItems: [
      {
        label: "Frequently Asked Questions",
        href: "/faqs",
        description: "Search answers on sessions, programmes, and privacy.",
      },
      {
        label: "Contact Us",
        href: "/contact",
        description: "Send a general question or feedback to our team.",
      },
    ],
  },
] as const;

export const PUBLIC_AUTH_LINKS = {
  signIn: { label: "Sign In", href: "/login" },
  createAccount: { label: "Get Started", href: "/register" },
} as const;

/**
 * Complete 4-column Public Footer Navigation (`Explore | Platform | Support | Legal`).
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
      { label: "Get Started", href: "/register" },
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
  extraMatchPrefixes: readonly string[] = [],
): boolean {
  const normalizedPath = pathname === "" ? "/" : pathname;
  const targets = [href, ...extraMatchPrefixes];

  return targets.some((target) => {
    if (target === "/") {
      return normalizedPath === "/";
    }
    if (!matchPrefix) {
      return normalizedPath === target;
    }
    return normalizedPath === target || normalizedPath.startsWith(`${target}/`);
  });
}
