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
 * Minimalist 4-Item PsychHub Public Website Header (`PUB-01`–`PUB-13`).
 * - BrandLogo (`>= 240px`) anchored left, linking cleanly to `/`.
 * - Streamlined 4 primary entries (`Professionals`, `Programmes`, `Services v`, `Support v`)
 *   with shared keyboard-accessible dropdown handling.
 * - `Sign In` + `Get Started` CTAs right, mobile drawer `< 1024px`.
 */
export function PublicHeader({
  surface = "white",
  currentPath,
  className,
}: PublicHeaderProps) {
  const routerPathname = usePathname();
  const pathname = currentPath ?? routerPathname ?? "/";

  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  const dropdownContainersRef = useRef<Record<string, HTMLLIElement | null>>({});
  const dropdownButtonsRef = useRef<Record<string, HTMLButtonElement | null>>({});
  const menuItemRefs = useRef<Record<string, Array<HTMLAnchorElement | null>>>({});
  const mobileToggleRef = useRef<HTMLButtonElement>(null);

  const baseId = useId();
  const mobileNavId = `${baseId}-mobile-nav`;

  useEffect(() => {
    setOpenMenuId(null);
    setMobileOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!openMenuId) return;

    const handlePointerDown = (event: MouseEvent | TouchEvent) => {
      const container = dropdownContainersRef.current[openMenuId];
      if (container && !container.contains(event.target as Node)) {
        setOpenMenuId(null);
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        const closingId = openMenuId;
        setOpenMenuId(null);
        dropdownButtonsRef.current[closingId]?.focus();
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
  }, [openMenuId]);

  const handleDropdownTriggerKeyDown = (
    itemId: string,
    event: React.KeyboardEvent<HTMLButtonElement>,
  ) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setOpenMenuId(itemId);
      requestAnimationFrame(() => {
        menuItemRefs.current[itemId]?.[0]?.focus();
      });
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setOpenMenuId(itemId);
      requestAnimationFrame(() => {
        const items = menuItemRefs.current[itemId] ?? [];
        items[items.length - 1]?.focus();
      });
    }
  };

  const handleMenuItemKeyDown = (
    itemId: string,
    index: number,
    total: number,
    event: React.KeyboardEvent<HTMLAnchorElement>,
  ) => {
    const items = menuItemRefs.current[itemId] ?? [];
    if (event.key === "ArrowDown") {
      event.preventDefault();
      items[(index + 1) % total]?.focus();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      items[(index - 1 + total) % total]?.focus();
    } else if (event.key === "Home") {
      event.preventDefault();
      items[0]?.focus();
    } else if (event.key === "End") {
      event.preventDefault();
      items[total - 1]?.focus();
    } else if (event.key === "Tab") {
      setOpenMenuId(null);
    }
  };

  return (
    <>
      <header
        className={cn(
          "sticky top-0 z-40 w-full border-b border-[var(--ph-color-border)]/75 backdrop-blur-md transition-colors",
          surface === "pearl"
            ? "bg-[var(--ph-ui-glass-pearl)]"
            : "bg-[var(--ph-color-surface-white)]/96",
          className,
        )}
      >
        <Container className="flex min-h-[78px] items-center justify-between gap-4 py-1 lg:grid lg:grid-cols-[1fr_auto_1fr]">
          <Link
            href="/"
            aria-label="PsychHub Home"
            className="inline-flex shrink-0 items-center justify-self-start rounded-[var(--ph-radius-sm)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]"
          >
            <BrandLogo
              surface={surface}
              variant="full-colour-800w"
              width={240}
            />
          </Link>

          <nav
            aria-label="Primary navigation"
            className="hidden lg:flex items-center justify-center justify-self-center"
          >
            <ul className="flex items-center gap-7 xl:gap-9">
              {PUBLIC_NAV_ITEMS.map((item) => {
                const active = isPublicNavItemActive(
                  pathname,
                  item.href,
                  item.matchPrefix,
                  item.extraMatchPrefixes,
                );

                if (item.subItems) {
                  const subItems = item.subItems;
                  const isOpen = openMenuId === item.id;
                  const menuId = `${baseId}-menu-${item.id}`;

                  return (
                    <li
                      key={item.id}
                      ref={(el) => {
                        dropdownContainersRef.current[item.id] = el;
                      }}
                      className="relative"
                    >
                      <button
                        ref={(el) => {
                          dropdownButtonsRef.current[item.id] = el;
                        }}
                        type="button"
                        aria-expanded={isOpen}
                        aria-haspopup="menu"
                        aria-controls={menuId}
                        onClick={() =>
                          setOpenMenuId((prev) =>
                            prev === item.id ? null : item.id,
                          )
                        }
                        onKeyDown={(e) =>
                          handleDropdownTriggerKeyDown(item.id, e)
                        }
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
                            isOpen && "rotate-180",
                          )}
                          aria-hidden="true"
                        />
                      </button>

                      {isOpen && (
                        <div
                          id={menuId}
                          role="menu"
                          aria-label={`${item.label} submenu`}
                          className="ph-glass-card absolute left-0 top-full mt-2 w-72 rounded-[var(--ph-radius-lg)] p-2"
                        >
                          {subItems.map((sub, idx) => (
                            <Link
                              key={sub.href}
                              ref={(el) => {
                                if (!menuItemRefs.current[item.id]) {
                                  menuItemRefs.current[item.id] = [];
                                }
                                menuItemRefs.current[item.id][idx] = el;
                              }}
                              href={sub.href}
                              role="menuitem"
                              onClick={() => setOpenMenuId(null)}
                              onKeyDown={(e) =>
                                handleMenuItemKeyDown(
                                  item.id,
                                  idx,
                                  subItems.length,
                                  e,
                                )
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

          <div className="hidden lg:flex shrink-0 items-center justify-self-end gap-2.5">
            <Link
              href={PUBLIC_AUTH_LINKS.signIn.href}
              className="inline-flex h-10 items-center justify-center whitespace-nowrap rounded-full px-4 text-[14px] font-semibold text-[var(--ph-color-midnight-navy)] transition-colors hover:bg-[var(--ph-color-pearl)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]"
            >
              {PUBLIC_AUTH_LINKS.signIn.label}
            </Link>
            <Link
              href={PUBLIC_AUTH_LINKS.createAccount.href}
              className="inline-flex h-10 items-center justify-center whitespace-nowrap rounded-full bg-[var(--ph-color-midnight-navy)] px-5 text-[14px] font-semibold text-[var(--ph-color-surface-white)] transition-colors hover:bg-[var(--ph-ui-navy-hover)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]"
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
