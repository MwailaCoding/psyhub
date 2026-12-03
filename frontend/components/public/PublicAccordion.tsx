"use client";

import React, { useId, useState } from "react";
import { ChevronDown, Minus, Plus } from "lucide-react";
import { cn } from "@/lib/utils/cn";

export interface PublicAccordionItem {
  id: string;
  title: string;
  subtitle?: string;
  numberBadge?: string;
  meta?: React.ReactNode;
  content: React.ReactNode;
}

export interface PublicAccordionProps {
  items: PublicAccordionItem[];
  /** "single" restricts to one open item at a time (`PUB-09` FAQs); "multiple" allows independent toggles (`PUB-07` curriculum). */
  mode?: "single" | "multiple";
  defaultOpenIds?: string[];
  openIds?: string[];
  onOpenIdsChange?: (nextOpenIds: string[]) => void;
  /** Displays Expand All / Collapse All toggle button when `mode="multiple"`. */
  showExpandAll?: boolean;
  iconVariant?: "chevron" | "plus-minus";
  variant?: "card" | "compact";
  className?: string;
}

/**
 * Accessible Accordion supporting both `mode="single"` (`PUB-01`, `PUB-09` FAQs)
 * and `mode="multiple"` with Expand All / Collapse All (`PUB-07` curriculum modules).
 */
export function PublicAccordion({
  items,
  mode = "single",
  defaultOpenIds = [],
  openIds,
  onOpenIdsChange,
  showExpandAll = false,
  iconVariant = "chevron",
  variant = "card",
  className,
}: PublicAccordionProps) {
  const baseId = useId();
  const [internalOpenIds, setInternalOpenIds] = useState<string[]>(() =>
    mode === "single" ? defaultOpenIds.slice(0, 1) : defaultOpenIds,
  );

  const isControlled = openIds !== undefined;
  const activeOpenIds = isControlled ? openIds : internalOpenIds;

  const updateOpenIds = (next: string[]) => {
    if (!isControlled) {
      setInternalOpenIds(next);
    }
    onOpenIdsChange?.(next);
  };

  const toggleItem = (id: string) => {
    const isCurrentlyOpen = activeOpenIds.includes(id);
    if (mode === "single") {
      updateOpenIds(isCurrentlyOpen ? [] : [id]);
      return;
    }
    updateOpenIds(
      isCurrentlyOpen
        ? activeOpenIds.filter((item) => item !== id)
        : [...activeOpenIds, id],
    );
  };

  const allExpanded =
    items.length > 0 && items.every((item) => activeOpenIds.includes(item.id));

  const handleToggleAll = () => {
    if (allExpanded) {
      updateOpenIds([]);
    } else {
      updateOpenIds(items.map((item) => item.id));
    }
  };

  return (
    <div className={cn("flex flex-col gap-3", className)}>
      {mode === "multiple" && showExpandAll && items.length > 1 && (
        <div className="flex justify-end">
          <button
            type="button"
            onClick={handleToggleAll}
            className="inline-flex min-h-[36px] items-center rounded-[var(--ph-radius-sm)] px-2.5 py-1 text-[13px] font-semibold text-[var(--ph-color-slate-blue)] transition-colors hover:bg-[var(--ph-color-surface-muted)] hover:text-[var(--ph-color-midnight-navy)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)] cursor-pointer"
          >
            {allExpanded ? "Collapse All" : "Expand All"}
          </button>
        </div>
      )}

      {items.map((item) => {
        const isOpen = activeOpenIds.includes(item.id);
        const triggerId = `${baseId}-trigger-${item.id}`;
        const panelId = `${baseId}-panel-${item.id}`;

        return (
          <div
            key={item.id}
            className={cn(
              "rounded-[var(--ph-radius-lg)] border bg-[var(--ph-color-surface-white)] transition-colors",
              isOpen
                ? "border-[var(--ph-ui-tint-slate-border)] shadow-[var(--ph-ui-shadow-sm)]"
                : "border-[var(--ph-color-border)]",
            )}
          >
            <h3 className="m-0">
              <button
                id={triggerId}
                type="button"
                aria-expanded={isOpen}
                aria-controls={panelId}
                onClick={() => toggleItem(item.id)}
                className={cn(
                  "flex w-full items-center justify-between gap-4 text-left transition-colors cursor-pointer",
                  "rounded-[var(--ph-radius-lg)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]",
                  variant === "compact" ? "px-4 py-3.5" : "px-5 py-4",
                )}
              >
                <span className="flex min-w-0 flex-1 items-start gap-3">
                  {item.numberBadge && (
                    <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[var(--ph-radius-sm)] bg-[var(--ph-ui-tint-slate-bg)] font-[family-name:var(--ph-font-display)] text-[13px] font-bold text-[var(--ph-color-midnight-navy)]">
                      {item.numberBadge}
                    </span>
                  )}
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="font-[family-name:var(--ph-font-display)] text-[15px] sm:text-[16px] font-semibold leading-snug text-[var(--ph-color-midnight-navy)]">
                      {item.title}
                    </span>
                    {item.subtitle && (
                      <span className="mt-0.5 text-[13px] font-normal text-[var(--ph-color-text-secondary)]">
                        {item.subtitle}
                      </span>
                    )}
                  </span>
                </span>

                <span className="flex shrink-0 items-center gap-3">
                  {item.meta && (
                    <span className="text-[12px] font-medium text-[var(--ph-color-text-secondary)]">
                      {item.meta}
                    </span>
                  )}
                  <span
                    aria-hidden="true"
                    className="inline-flex h-7 w-7 items-center justify-center rounded-full text-[var(--ph-color-midnight-navy)]"
                  >
                    {iconVariant === "plus-minus" ? (
                      isOpen ? (
                        <Minus className="h-4 w-4" />
                      ) : (
                        <Plus className="h-4 w-4" />
                      )
                    ) : (
                      <ChevronDown
                        className={cn(
                          "h-4 w-4 transition-transform duration-150",
                          isOpen && "rotate-180",
                        )}
                      />
                    )}
                  </span>
                </span>
              </button>
            </h3>

            <div
              id={panelId}
              role="region"
              aria-labelledby={triggerId}
              hidden={!isOpen}
              className={cn(
                "border-t border-[var(--ph-color-border)] text-[14px] leading-relaxed text-[var(--ph-color-text-primary)]",
                variant === "compact" ? "px-4 py-3.5" : "px-5 py-4",
              )}
            >
              {item.content}
            </div>
          </div>
        );
      })}
    </div>
  );
}
