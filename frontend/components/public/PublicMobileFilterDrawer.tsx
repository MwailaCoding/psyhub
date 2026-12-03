"use client";

import React, { useEffect, useId, useRef, useState } from "react";
import { SlidersHorizontal, X } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/utils/cn";
import {
  PublicFilterSidebar,
  type PublicFilterGroup,
} from "./PublicFilterSidebar";

export interface PublicMobileFilterDrawerProps {
  title?: string;
  subtitle?: string;
  triggerLabel?: string;
  activeCount?: number;
  groups: PublicFilterGroup[];
  onClearAll?: () => void;
  onApply?: () => void;
  clearLabel?: string;
  applyLabel?: string;
  className?: string;
}

/**
 * Responsive Mobile/Tablet Filter Drawer (`< 1024px`) for `PUB-04` and `PUB-06` (`CONFLICT-02`).
 * Renders a touch-friendly trigger button and accessible slide-over dialog with Escape/backdrop dismissal.
 */
export function PublicMobileFilterDrawer({
  title = "Filters",
  subtitle,
  triggerLabel = "Filters",
  activeCount = 0,
  groups,
  onClearAll,
  onApply,
  clearLabel = "Clear All",
  applyLabel = "Apply Filters",
  className,
}: PublicMobileFilterDrawerProps) {
  const [open, setOpen] = useState(false);
  const drawerId = useId();
  const titleId = useId();
  const triggerRef = useRef<HTMLButtonElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;

    closeRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  const handleClose = () => {
    setOpen(false);
    triggerRef.current?.focus();
  };

  return (
    <div className={cn("lg:hidden", className)}>
      <Button
        ref={triggerRef}
        type="button"
        variant="outline"
        size="md"
        aria-expanded={open}
        aria-controls={drawerId}
        onClick={() => setOpen(true)}
        leftIcon={<SlidersHorizontal className="h-4 w-4" aria-hidden="true" />}
        className="min-h-[44px] rounded-full"
      >
        <span>{triggerLabel}</span>
        {activeCount > 0 && (
          <Badge variant="navy" className="ml-1 rounded-full px-2 py-0 text-[11px]">
            {activeCount}
          </Badge>
        )}
      </Button>

      {open && (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-[var(--ph-ui-navy-backdrop)] backdrop-blur-[1px]"
          onClick={(event) => {
            if (event.target === event.currentTarget) {
              handleClose();
            }
          }}
        >
          <div
            id={drawerId}
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            className="flex h-full w-full max-w-sm flex-col bg-[var(--ph-color-surface-white)] shadow-[var(--ph-ui-shadow-lg)]"
          >
            <div className="flex items-start justify-between gap-3 border-b border-[var(--ph-color-border)] px-5 py-4">
              <div>
                <h2
                  id={titleId}
                  className="font-[family-name:var(--ph-font-display)] text-[18px] font-bold text-[var(--ph-color-midnight-navy)]"
                >
                  {title}
                </h2>
                {subtitle && (
                  <p className="mt-0.5 text-[13px] text-[var(--ph-color-text-secondary)]">
                    {subtitle}
                  </p>
                )}
              </div>

              <button
                ref={closeRef}
                type="button"
                onClick={handleClose}
                aria-label="Close filters"
                className="inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] text-[var(--ph-color-midnight-navy)] hover:bg-[var(--ph-color-pearl)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)] cursor-pointer"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto px-5 py-4">
              <PublicFilterSidebar
                embedded
                groups={groups}
                clearLabel={clearLabel}
                applyLabel={applyLabel}
                onClearAll={() => {
                  onClearAll?.();
                }}
                onApply={() => {
                  onApply?.();
                  handleClose();
                }}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
