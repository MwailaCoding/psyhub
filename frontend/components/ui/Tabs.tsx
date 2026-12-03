"use client";

import React, { useId, useState } from "react";
import { cn } from "@/lib/utils/cn";

export interface TabItem {
  id: string;
  label: string;
  badge?: string | number;
  disabled?: boolean;
  content: React.ReactNode;
}

export interface TabsProps {
  items: TabItem[];
  defaultTabId?: string;
  activeTabId?: string;
  onTabChange?: (tabId: string) => void;
  className?: string;
}

export function Tabs({
  items,
  defaultTabId,
  activeTabId,
  onTabChange,
  className,
}: TabsProps) {
  const baseId = useId();
  const [internalId, setInternalId] = useState(
    () => defaultTabId ?? items[0]?.id ?? "",
  );
  const currentId = activeTabId ?? internalId;

  const selectTab = (id: string) => {
    if (activeTabId === undefined) {
      setInternalId(id);
    }
    onTabChange?.(id);
  };

  const activeItem = items.find((item) => item.id === currentId) ?? items[0];

  return (
    <div className={cn("w-full", className)}>
      <div
        role="tablist"
        aria-orientation="horizontal"
        className="flex flex-wrap gap-1 border-b border-[var(--ph-color-border)]"
      >
        {items.map((item) => {
          const isSelected = item.id === activeItem?.id;
          return (
            <button
              key={item.id}
              id={`${baseId}-tab-${item.id}`}
              role="tab"
              type="button"
              aria-selected={isSelected}
              aria-controls={`${baseId}-panel-${item.id}`}
              disabled={item.disabled}
              onClick={() => selectTab(item.id)}
              className={cn(
                "inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-[14px] font-medium transition-colors duration-150 cursor-pointer",
                "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]",
                "disabled:opacity-50 disabled:cursor-not-allowed",
                isSelected
                  ? "border-[var(--ph-color-midnight-navy)] text-[var(--ph-color-midnight-navy)] font-semibold"
                  : "border-transparent text-[var(--ph-color-text-secondary)] hover:text-[var(--ph-color-midnight-navy)] hover:border-[var(--ph-color-cool-grey)]",
              )}
            >
              <span>{item.label}</span>
              {item.badge !== undefined && (
                <span className="rounded-[var(--ph-radius-sm)] bg-[var(--ph-color-surface-muted)] px-1.5 py-0.5 text-xs font-semibold text-[var(--ph-color-text-primary)]">
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {activeItem && (
        <div
          id={`${baseId}-panel-${activeItem.id}`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-${activeItem.id}`}
          className="pt-4"
        >
          {activeItem.content}
        </div>
      )}
    </div>
  );
}
