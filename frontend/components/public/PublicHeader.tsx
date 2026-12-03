"use client";

import React, { useEffect, useId, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronDown, Menu } from "lucide-react";
import { BrandLogo } from "@/components/brand/BrandLogo";
import { Container } from "@/components/layout/Container";
import { cn } from "@/lib/utils/cn";
import { PublicMobileNav } from "./PublicMobileNav";
import {
  PUBLIC_AUTH_LINKS,
  PUBLIC_NAV_ITEMS,
  isPublicNavItemActive,
} from "./navigation";

export interface PublicHeaderProps {
  /** Surface variant matching Pearl or White header backgrounds. */
  surface?: "white" | "pearl";
  /** Optional explicit pathname override (useful in unit tests or static previews). */
  currentPath?: string;
  className?: string;
}

/**
 * Canonical PsychHub Public Website Header (`PUB-01`–`PUB-13`).
 * - Enforces BrandLogo >= 240px with 1344:443 locked aspect ratio (`CONFLICT-05`).
 * - Canonical 8-link desktop nav + keyboard-accessible Services dropdown (`CONFLICT-13`).
 * - Midnight Navy bold active text + Soft Gold bottom accent (`CONFLICT-06`).
 * - Responsive mobile drawer < 1024px leaving clean room at 375px (`CONFLICT-02`).
 */
export function PublicHeader({
  surface = "white",
  currentPath,
  className,
}: PublicHeaderProps) {
  const routerPathname = usePathname();
  const pathname = currentPath ?? routerPathname ?? "/";

  const [servicesOpen, setServicesOpen] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const servicesContainerRef = useRef<HTMLLIElement>(null);
  const servicesButtonRef = useRef<HTMLButtonElement>(null);
  const menuItemRefs = useRef<Array<HTMLAnchorElement | null>>([]);
  const mobileToggleRef = useRef<HTMLButtonElement>(null);

  const servicesMenuId = useId();
  const mobileNavId = useId();

  useEffect(() => {
    setServicesOpen(false);
    setMobileOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!servicesOpen) return;

    const handlePointerDown = (event: MouseEvent | TouchEvent) => {
      if (
        servicesContainerRef.current &&
        !servicesContainerRef.current.contains(event.target as Node)
      ) {
        setServicesOpen(false);
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setServicesOpen(false);
        servicesButtonRef.current?.focus();
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("touchstart", handlePointerDown);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("touchstart", handlePointerDown);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [servicesOpen]);

  const handleServicesTriggerKeyDown = (
    event: React.KeyboardEvent<HTMLButtonElement>,
  ) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setServicesOpen(true);
      requestAnimationFrame(() => {
        menuItemRefs.current[0]?.focus();
      });
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setServicesOpen(true);
      requestAnimationFrame(() => {
        const lastIndex = menuItemRefs.current.length - 1;
        menuItemRefs.current[lastIndex]?.focus();
      });
    }
  };

  const handleMenuItemKeyDown = (
    index: number,
    total: number,
    event: React.KeyboardEvent<HTMLAnchorElement>,
  ) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      menuItemRefs.current[(index + 1) % total]?.focus();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      menuItemRefs.current[(index - 1 + total) % total]?.focus();
    } else if (event.key === "Home") {
      event.preventDefault();
      menuItemRefs.current[0]?.focus();
    } else if (event.key === "End") {
      event.preventDefault();
      menuItemRefs.current[total - 1]?.focus();
    } else if (event.key === "Tab") {
      setServicesOpen(false);
    }
  };

  return (
    <>
      <header
        className={cn(
          "sticky top-0 z-40 w-full border-b border-[var(--ph-color-border)] backdrop-blur-sm",
          surface === "pearl"
            ? "bg-[var(--ph-color-pearl)]/95"
            : "bg-[var(--ph-color-surface-white)]/95",
          className,
        )}
      >
        <Container className="flex h-[76px] items-center justify-between gap-3">
          <Link
            href="/"
            aria-label="PsychHub Home"
            className="inline-flex shrink-0 items-center rounded-[var(--ph-radius-sm)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]"
          >
            <BrandLogo
              surface={surface}
              variant="full-colour-800w"
              width={240}
            />
          </Link>

          <nav
            aria-label="Primary navigation"
            className="hidden lg:flex items-center"
          >
            <ul className="flex items-center gap-4 xl:gap-5">
              {PUBLIC_NAV_ITEMS.map((item) => {
                const active = isPublicNavItemActive(
                  pathname,
                  item.href,
                  item.matchPrefix,
                );

                if (item.subItems) {
                  const subItems = item.subItems;
                  return (
                    <li
                      key={item.id}
                      ref={servicesContainerRef}
                      className="relative"
                    >
                      <button
                        ref={servicesButtonRef}
                        type="button"
                        aria-expanded={servicesOpen}
                        aria-haspopup="menu"
                        aria-controls={servicesMenuId}
                        onClick={() => setServicesOpen((prev) => !prev)}
                        onKeyDown={handleServicesTriggerKeyDown}
                        className={cn(
                          "inline-flex items-center gap-1 whitespace-nowrap border-b-2 py-2 text-[14px] transition-colors cursor-pointer",
                          "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]",
                          active
                            ? "border-[var(--ph-color-soft-gold)] font-semibold text-[var(--ph-color-midnight-navy)]"
                            : "border-transparent font-medium text-[var(--ph-color-text-primary)] hover:text-[var(--ph-color-slate-blue)]",
                        )}
                      >
                        <span>{item.label}</span>
                        <ChevronDown
                          className={cn(
                            "h-3.5 w-3.5 transition-transform duration-150",
                            servicesOpen && "rotate-180",
                          )}
                          aria-hidden="true"
                        />
                      </button>

                      {servicesOpen && (
                        <div
                          id={servicesMenuId}
                          role="menu"
                          aria-label="Services submenu"
                          className="absolute left-0 top-full mt-2 w-72 rounded-[var(--ph-radius-lg)] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-2 shadow-[var(--ph-ui-shadow-lg)]"
                        >
                          {subItems.map((sub, idx) => (
                            <Link
                              key={sub.href}
                              ref={(el) => {
                                menuItemRefs.current[idx] = el;
                              }}
                              href={sub.href}
                              role="menuitem"
                              onClick={() => setServicesOpen(false)}
                              onKeyDown={(e) =>
                                handleMenuItemKeyDown(idx, subItems.length, e)
                              }
                              className="flex flex-col rounded-[var(--ph-radius-md)] px-3 py-2.5 transition-colors hover:bg-[var(--ph-color-pearl)] focus:bg-[var(--ph-color-pearl)] focus-visible:outline-2 focus-visible:outline-[var(--ph-ui-focus-ring)]"
                            >
                              <span className="text-[14px] font-semibold text-[var(--ph-color-midnight-navy)]">
                                {sub.label}
                              </span>
                              {sub.description && (
                                <span className="mt-0.5 text-[12px] leading-snug text-[var(--ph-color-text-secondary)]">
                                  {sub.description}
                                </span>
                              )}
                            </Link>
                          ))}
                        </div>
                      )}
                    </li>
                  );
                }

                return (
                  <li key={item.id}>
                    <Link
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                      className={cn(
                        "inline-flex items-center whitespace-nowrap border-b-2 py-2 text-[14px] transition-colors",
                        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]",
                        active
                          ? "border-[var(--ph-color-soft-gold)] font-semibold text-[var(--ph-color-midnight-navy)]"
                          : "border-transparent font-medium text-[var(--ph-color-text-primary)] hover:text-[var(--ph-color-slate-blue)]",
                      )}
                    >
                      {item.label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>

          <div className="hidden lg:flex shrink-0 items-center gap-2.5">
            <Link
              href={PUBLIC_AUTH_LINKS.signIn.href}
              className="inline-flex h-10 items-center justify-center whitespace-nowrap rounded-full border border-[var(--ph-ui-input-border)] bg-[var(--ph-color-surface-white)] px-4 text-[14px] font-semibold text-[var(--ph-color-midnight-navy)] transition-colors hover:bg-[var(--ph-color-pearl)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]"
            >
              {PUBLIC_AUTH_LINKS.signIn.label}
            </Link>
            <Link
              href={PUBLIC_AUTH_LINKS.createAccount.href}
              className="inline-flex h-10 items-center justify-center whitespace-nowrap rounded-full bg-[var(--ph-color-midnight-navy)] px-4 text-[14px] font-semibold text-[var(--ph-color-surface-white)] transition-colors hover:bg-[var(--ph-ui-navy-hover)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]"
            >
              {PUBLIC_AUTH_LINKS.createAccount.label}
            </Link>
          </div>

          <button
            ref={mobileToggleRef}
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label={
              mobileOpen ? "Close navigation menu" : "Open navigation menu"
            }
            aria-expanded={mobileOpen}
            aria-controls={mobileNavId}
            className="inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] text-[var(--ph-color-midnight-navy)] transition-colors hover:bg-[var(--ph-color-pearl)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)] lg:hidden cursor-pointer"
          >
            <Menu className="h-5 w-5" aria-hidden="true" />
          </button>
        </Container>
      </header>

      <PublicMobileNav
        id={mobileNavId}
        open={mobileOpen}
        onClose={() => setMobileOpen(false)}
        currentPath={pathname}
        returnFocusRef={mobileToggleRef}
      />
    </>
  );
}
