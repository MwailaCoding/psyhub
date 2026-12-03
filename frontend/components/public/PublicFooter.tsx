"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { BrandLogo } from "@/components/brand/BrandLogo";
import { Container } from "@/components/layout/Container";
import { cn } from "@/lib/utils/cn";
import { PUBLIC_FOOTER_COLUMNS, isPublicNavItemActive } from "./navigation";

export interface PublicFooterProps {
  /** Optional explicit pathname override (useful in unit tests). */
  currentPath?: string;
  className?: string;
}

/**
 * Canonical 4-column PsychHub Public Website Footer (`PUB-01`–`PUB-13`).
 * - Midnight Navy background with monochrome white BrandLogo (`BRAND-DEC-07`).
 * - 4 columns: Explore, Platform, Support, Legal (`PUBLIC_WEBSITE_ROUTE_MAP.md` §3.3).
 * - Zero decorative non-functional social icons (`CONFLICT-12`).
 * - Active link highlighted in Soft Gold on Midnight Navy (`7.53:1` WCAG AAA).
 */
export function PublicFooter({ currentPath, className }: PublicFooterProps) {
  const routerPathname = usePathname();
  const pathname = currentPath ?? routerPathname ?? "/";

  return (
    <footer
      className={cn(
        "w-full bg-[var(--ph-color-midnight-navy)] text-[var(--ph-color-surface-white)]",
        className,
      )}
    >
      <Container className="py-12 lg:py-14">
        <div className="flex flex-col gap-10 lg:flex-row lg:items-start lg:gap-10">
          {/* Brand Column */}
          <div className="flex flex-col gap-3 lg:w-64 lg:shrink-0">
            <Link
              href="/"
              aria-label="PsychHub Home"
              className="inline-flex w-fit items-center rounded-[var(--ph-radius-sm)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-color-soft-gold)]"
            >
              <BrandLogo surface="navy" width={240} />
            </Link>
            <p className="max-w-xs text-[14px] leading-relaxed text-[var(--ph-color-cool-grey)]">
              Mental wellness support and learning, in one place.
            </p>
          </div>

          {/* Vertical Cool Grey Divider on Desktop */}
          <div
            aria-hidden="true"
            className="hidden lg:block w-px self-stretch bg-[var(--ph-ui-navy-divider)]"
          />

          {/* 4 Link Columns */}
          <div className="grid flex-1 grid-cols-2 gap-8 sm:grid-cols-4">
            {PUBLIC_FOOTER_COLUMNS.map((column) => (
              <div key={column.title} className="flex flex-col gap-3">
                <h2 className="font-[family-name:var(--ph-font-display)] text-[14px] font-semibold tracking-wide text-[var(--ph-color-surface-white)]">
                  {column.title}
                </h2>
                <ul className="flex flex-col gap-2">
                  {column.links.map((link) => {
                    const active = isPublicNavItemActive(
                      pathname,
                      link.href,
                      link.href !== "/",
                    );
                    return (
                      <li key={`${column.title}-${link.label}`}>
                        <Link
                          href={link.href}
                          aria-current={active ? "page" : undefined}
                          className={cn(
                            "inline-block py-0.5 text-[14px] transition-colors",
                            "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-color-soft-gold)]",
                            active
                              ? "font-semibold text-[var(--ph-color-soft-gold)]"
                              : "text-[var(--ph-color-cool-grey)] hover:text-[var(--ph-color-surface-white)]",
                          )}
                        >
                          {link.label}
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </div>
        </div>

        {/* Bottom Copyright Bar */}
        <div className="mt-10 border-t border-[var(--ph-ui-navy-divider)] pt-6 text-center">
          <p className="text-[13px] text-[var(--ph-color-cool-grey)]">
            &copy; 2026 PsychHub. All rights reserved.
          </p>
        </div>
      </Container>
    </footer>
  );
}
