"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ChevronDown, X } from "lucide-react";
import { BrandLogo } from "@/components/brand/BrandLogo";
import { cn } from "@/lib/utils/cn";
import {
  PUBLIC_AUTH_LINKS,
  PUBLIC_NAV_ITEMS,
  isPublicNavItemActive,
} from "./navigation";

export interface PublicMobileNavProps {
  id: string;
  open: boolean;
  onClose: () => void;
  currentPath: string;
  returnFocusRef?: React.RefObject<HTMLButtonElement | null>;
}

/**
 * Responsive mobile/tablet navigation drawer (`< 1024px`).
 * Supports Escape dismissal, backdrop click, explicit close button (`>= 44x44px`),
 * expandable Services sub-links, and zero horizontal overflow at 375px.
 */
export function PublicMobileNav({
  id,
  open,
  onClose,
  currentPath,
  returnFocusRef,
}: PublicMobileNavProps) {
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const [expandedIds, setExpandedIds] = useState<string[]>(() =>
    PUBLIC_NAV_ITEMS.filter(
      (item) =>
        item.subItems &&
        isPublicNavItemActive(
          currentPath,
          item.href,
          item.matchPrefix,
          item.extraMatchPrefixes,
        ),
    ).map((item) => item.id),
  );

  const toggleSection = (sectionId: string) => {
    setExpandedIds((prev) =>
      prev.includes(sectionId)
        ? prev.filter((idItem) => idItem !== sectionId)
        : [...prev, sectionId],
    );
  };

  useEffect(() => {
    if (!open) return;

    closeButtonRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
        returnFocusRef?.current?.focus();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [open, onClose, returnFocusRef]);

  if (!open) {
    return null;
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-[var(--ph-ui-navy-backdrop)] backdrop-blur-[1px] lg:hidden"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
          returnFocusRef?.current?.focus();
        }
      }}
    >
      <div
        id={id}
        role="dialog"
        aria-modal="true"
        aria-label="Public website navigation"
        className="flex h-full w-full max-w-sm flex-col overflow-y-auto bg-[var(--ph-color-surface-white)] shadow-[var(--ph-ui-shadow-lg)]"
      >
        <div className="flex items-center justify-between gap-3 border-b border-[var(--ph-color-border)] px-4 py-3.5">
          <Link
            href="/"
            onClick={onClose}
            aria-label="PsychHub Home"
            className="inline-flex shrink-0 items-center focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]"
          >
            <BrandLogo surface="white" variant="full-colour-800w" width={240} />
          </Link>

          <button
            ref={closeButtonRef}
            type="button"
            onClick={() => {
              onClose();
              returnFocusRef?.current?.focus();
            }}
            aria-label="Close navigation menu"
            className="inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] text-[var(--ph-color-midnight-navy)] transition-colors hover:bg-[var(--ph-color-pearl)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)] cursor-pointer"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        <nav aria-label="Mobile navigation" className="flex-1 px-4 py-5">
          <ul className="flex flex-col gap-1.5">
            {PUBLIC_NAV_ITEMS.map((item) => {
              const active = isPublicNavItemActive(
                currentPath,
                item.href,
                item.matchPrefix,
                item.extraMatchPrefixes,
              );

              if (item.subItems) {
                const isExpanded = expandedIds.includes(item.id);
                const submenuId = `${id}-${item.id}-submenu`;
                return (
                  <li key={item.id} className="flex flex-col">
                    <button
                      type="button"
                      aria-expanded={isExpanded}
                      aria-controls={submenuId}
                      onClick={() => toggleSection(item.id)}
                      className={cn(
                        "flex min-h-[44px] w-full items-center justify-between rounded-[var(--ph-radius-md)] border-l-[3px] px-3.5 py-2.5 text-left text-[15px] transition-colors cursor-pointer",
                        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]",
                        active
                          ? "border-[var(--ph-color-soft-gold)] bg-[var(--ph-ui-tint-slate-bg)] font-semibold text-[var(--ph-color-midnight-navy)]"
                          : "border-transparent font-medium text-[var(--ph-color-text-primary)] hover:bg-[var(--ph-color-pearl)]",
                      )}
                    >
                      <span>{item.label}</span>
                      <ChevronDown
                        className={cn(
                          "h-4 w-4 transition-transform duration-150",
                          isExpanded && "rotate-180",
                        )}
                        aria-hidden="true"
                      />
                    </button>

                    {isExpanded && (
                      <ul
                        id={submenuId}
                        className="mt-1 ml-4 flex flex-col gap-1 border-l border-[var(--ph-color-border)] pl-3"
                      >
                        {item.subItems.map((sub) => (
                          <li key={sub.href}>
                            <Link
                              href={sub.href}
                              onClick={onClose}
                              className="flex min-h-[44px] flex-col justify-center rounded-[var(--ph-radius-sm)] px-3 py-2 text-[14px] font-medium text-[var(--ph-color-slate-blue)] transition-colors hover:bg-[var(--ph-color-pearl)] hover:text-[var(--ph-color-midnight-navy)]"
                            >
                              <span>{sub.label}</span>
                              {sub.description && (
                                <span className="mt-0.5 text-[12px] font-normal text-[var(--ph-color-text-secondary)]">
                                  {sub.description}
                                </span>
                              )}
                            </Link>
                          </li>
                        ))}
                      </ul>
                    )}
                  </li>
                );
              }

              return (
                <li key={item.id}>
                  <Link
                    href={item.href}
                    onClick={onClose}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "flex min-h-[44px] items-center rounded-[var(--ph-radius-md)] border-l-[3px] px-3.5 py-2.5 text-[15px] transition-colors",
                      "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]",
                      active
                        ? "border-[var(--ph-color-soft-gold)] bg-[var(--ph-ui-tint-slate-bg)] font-semibold text-[var(--ph-color-midnight-navy)]"
                        : "border-transparent font-medium text-[var(--ph-color-text-primary)] hover:bg-[var(--ph-color-pearl)] hover:text-[var(--ph-color-midnight-navy)]",
                    )}
                  >
                    {item.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="border-t border-[var(--ph-color-border)] bg-[var(--ph-color-pearl)] px-4 py-4">
          <div className="flex flex-col gap-2.5">
            <Link
              href={PUBLIC_AUTH_LINKS.signIn.href}
              onClick={onClose}
              className="inline-flex min-h-[44px] w-full items-center justify-center rounded-full border border-[var(--ph-ui-input-border)] bg-[var(--ph-color-surface-white)] px-5 py-2.5 text-[14px] font-semibold text-[var(--ph-color-midnight-navy)] transition-colors hover:bg-[var(--ph-color-surface-muted)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]"
            >
              {PUBLIC_AUTH_LINKS.signIn.label}
            </Link>
            <Link
              href={PUBLIC_AUTH_LINKS.createAccount.href}
              onClick={onClose}
              className="inline-flex min-h-[44px] w-full items-center justify-center rounded-full bg-[var(--ph-color-midnight-navy)] px-5 py-2.5 text-[14px] font-semibold text-[var(--ph-color-surface-white)] transition-colors hover:bg-[var(--ph-ui-navy-hover)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]"
            >
              {PUBLIC_AUTH_LINKS.createAccount.label}
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
