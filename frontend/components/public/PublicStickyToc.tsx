"use client";

import React, { useEffect, useId, useState } from "react";
import { Card } from "@/components/ui/Card";
import { Select } from "@/components/ui/Select";
import { cn } from "@/lib/utils/cn";

export interface PublicTocItem {
  id: string;
  label: string;
}

export interface PublicStickyTocProps {
  title?: string;
  items: PublicTocItem[];
  activeId?: string;
  onSelect?: (id: string) => void;
  observeSections?: boolean;
  className?: string;
}

/**
 * Sticky Legal / Document Table of Contents (`PUB-11`, `PUB-12`).
 * - Desktop (`>= 1024px`): Sticky white card with active cool-blue tint & Soft Gold left indicator.
 * - Mobile & Tablet (`< 1024px`): Compact top `<Select>` jump menu.
 */
export function PublicStickyToc({
  title = "On this page",
  items,
  activeId,
  onSelect,
  observeSections = true,
  className,
}: PublicStickyTocProps) {
  const selectId = useId();
  const [internalActiveId, setInternalActiveId] = useState(
    () => items[0]?.id ?? "",
  );
  const currentActiveId = activeId ?? internalActiveId;

  useEffect(() => {
    if (
      !observeSections ||
      activeId !== undefined ||
      typeof IntersectionObserver === "undefined" ||
      items.length === 0
    ) {
      return;
    }

    const elements = items
      .map((item) => document.getElementById(item.id))
      .filter((el): el is HTMLElement => el !== null);

    if (elements.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort(
            (a, b) => a.boundingClientRect.top - b.boundingClientRect.top,
          );
        if (visible[0]?.target.id) {
          setInternalActiveId(visible[0].target.id);
        }
      },
      { rootMargin: "-96px 0px -65% 0px", threshold: 0.1 },
    );

    for (const el of elements) {
      observer.observe(el);
    }

    return () => observer.disconnect();
  }, [items, activeId, observeSections]);

  const handleJump = (id: string, scroll = false) => {
    if (activeId === undefined) {
      setInternalActiveId(id);
    }
    onSelect?.(id);
    if (scroll && typeof document !== "undefined") {
      const target = document.getElementById(id);
      if (target && typeof target.scrollIntoView === "function") {
        target.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }
  };

  return (
    <div className={cn("w-full", className)}>
      {/* Mobile / Tablet Compact Jump Menu */}
      <div className="lg:hidden">
        <Card surface="white" padding="sm">
          <label
            htmlFor={selectId}
            className="mb-1.5 block font-[family-name:var(--ph-font-display)] text-[14px] font-bold text-[var(--ph-color-midnight-navy)]"
          >
            {title}
          </label>
          <Select
            id={selectId}
            value={currentActiveId}
            onChange={(event) => handleJump(event.target.value, true)}
            options={items.map((item) => ({
              value: item.id,
              label: item.label,
            }))}
          />
        </Card>
      </div>

      {/* Desktop Sticky TOC Card */}
      <div className="hidden lg:block lg:sticky lg:top-24">
        <div className="ph-glass-card rounded-[var(--ph-radius-xl)] p-5">
          <h2 className="mb-3 font-[family-name:var(--ph-font-display)] text-[16px] font-bold text-[var(--ph-color-midnight-navy)]">
            {title}
          </h2>
          <nav aria-label={title}>
            <ul className="flex flex-col gap-1">
              {items.map((item) => {
                const isActive = item.id === currentActiveId;
                return (
                  <li key={item.id}>
                    <a
                      href={`#${item.id}`}
                      aria-current={isActive ? "location" : undefined}
                      onClick={() => handleJump(item.id, false)}
                      className={cn(
                        "block rounded-[var(--ph-radius-sm)] border-l-[3px] px-3 py-2 text-[14px] leading-snug transition-colors",
                        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]",
                        isActive
                          ? "border-[var(--ph-color-soft-gold)] bg-[var(--ph-ui-tint-slate-bg)] font-semibold text-[var(--ph-color-midnight-navy)]"
                          : "border-transparent font-medium text-[var(--ph-color-text-secondary)] hover:bg-[var(--ph-color-pearl)]/70 hover:text-[var(--ph-color-midnight-navy)]",
                      )}
                    >
                      {item.label}
                    </a>
                  </li>
                );
              })}
            </ul>
          </nav>
        </div>
      </div>
    </div>
  );
}
