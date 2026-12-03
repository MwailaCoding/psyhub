import React from "react";
import Link, { type LinkProps } from "next/link";
import { cn } from "@/lib/utils/cn";

export interface NavLinkProps extends LinkProps {
  active?: boolean;
  surface?: "light" | "dark";
  icon?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}

export function NavLink({
  active = false,
  surface = "light",
  icon,
  children,
  className,
  ...props
}: NavLinkProps) {
  const lightClasses = active
    ? "bg-[var(--ph-color-pearl)] text-[var(--ph-color-midnight-navy)] border-[var(--ph-color-soft-gold)] font-semibold"
    : "text-[var(--ph-color-slate-blue)] border-transparent hover:bg-[var(--ph-color-surface-muted)] hover:text-[var(--ph-color-midnight-navy)]";

  const darkClasses = active
    ? "bg-[#163159] text-[var(--ph-color-surface-white)] border-[var(--ph-color-soft-gold)] font-semibold"
    : "text-[var(--ph-color-cool-grey)] border-transparent hover:bg-[#13294B] hover:text-[var(--ph-color-surface-white)]";

  return (
    <Link
      aria-current={active ? "page" : undefined}
      className={cn(
        "inline-flex items-center gap-2 rounded-[var(--ph-radius-md)] border px-3 py-2 text-[14px] transition-colors duration-150",
        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]",
        surface === "dark" ? darkClasses : lightClasses,
        className,
      )}
      {...props}
    >
      {icon && <span className="inline-flex shrink-0">{icon}</span>}
      <span>{children}</span>
    </Link>
  );
}
