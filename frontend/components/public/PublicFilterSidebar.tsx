"use client";

import React, { useId, useState } from "react";
import { ChevronDown, ChevronUp, SlidersHorizontal } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Checkbox } from "@/components/ui/Checkbox";
import { RadioGroup, type RadioOption } from "@/components/ui/RadioGroup";
import { Select, type SelectOption } from "@/components/ui/Select";
import { cn } from "@/lib/utils/cn";

export interface FilterCheckboxOption {
  value: string;
  label: string;
  count?: number;
  disabled?: boolean;
}

interface FilterGroupBase {
  id: string;
  title: string;
  icon?: React.ReactNode;
  disabled?: boolean;
  unavailableNote?: string;
  defaultCollapsed?: boolean;
}

export interface CheckboxFilterGroup extends FilterGroupBase {
  type: "checkbox";
  options: FilterCheckboxOption[];
  selectedValues: string[];
  onToggle: (value: string) => void;
  initialVisibleCount?: number;
}

export interface RadioFilterGroup extends FilterGroupBase {
  type: "radio";
  name: string;
  options: RadioOption[];
  value: string;
  onChange: (value: string) => void;
}

export interface SelectFilterGroup extends FilterGroupBase {
  type: "select";
  options: SelectOption[];
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
}

export type PublicFilterGroup =
  | CheckboxFilterGroup
  | RadioFilterGroup
  | SelectFilterGroup;

export interface PublicFilterSidebarProps {
  title?: string;
  subtitle?: string;
  groups: PublicFilterGroup[];
  onClearAll?: () => void;
  onApply?: () => void;
  clearLabel?: string;
  applyLabel?: string;
  /** Render flat without outer Card chrome (used inside mobile drawer). */
  embedded?: boolean;
  className?: string;
}

function FilterGroupSection({ group }: { group: PublicFilterGroup }) {
  const [collapsed, setCollapsed] = useState(Boolean(group.defaultCollapsed));
  const [showAll, setShowAll] = useState(false);
  const contentId = useId();
  const selectId = useId();

  const visibleCheckboxOptions =
    group.type === "checkbox" &&
    group.initialVisibleCount !== undefined &&
    !showAll
      ? group.options.slice(0, group.initialVisibleCount)
      : group.type === "checkbox"
        ? group.options
        : [];

  const hasMoreOptions =
    group.type === "checkbox" &&
    group.initialVisibleCount !== undefined &&
    group.options.length > group.initialVisibleCount;

  return (
    <div className="border-b border-[var(--ph-color-border)] py-4 first:pt-0 last:border-b-0 last:pb-0">
      <button
        type="button"
        aria-expanded={!collapsed}
        aria-controls={contentId}
        onClick={() => setCollapsed((prev) => !prev)}
        className="flex w-full items-center justify-between gap-2 py-1 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)] cursor-pointer"
      >
        <span className="inline-flex items-center gap-2 text-[14px] font-semibold text-[var(--ph-color-midnight-navy)]">
          {group.icon && (
            <span className="inline-flex shrink-0 text-[var(--ph-color-slate-blue)]">
              {group.icon}
            </span>
          )}
          <span>{group.title}</span>
        </span>
        {collapsed ? (
          <ChevronDown
            className="h-4 w-4 shrink-0 text-[var(--ph-color-text-secondary)]"
            aria-hidden="true"
          />
        ) : (
          <ChevronUp
            className="h-4 w-4 shrink-0 text-[var(--ph-color-text-secondary)]"
            aria-hidden="true"
          />
        )}
      </button>

      <div id={contentId} hidden={collapsed} className="mt-3">
        {group.unavailableNote && (
          <p className="mb-2.5 rounded-[var(--ph-radius-sm)] bg-[var(--ph-color-surface-muted)] px-2.5 py-1.5 text-[12px] leading-snug text-[var(--ph-color-text-secondary)]">
            {group.unavailableNote}
          </p>
        )}

        {group.type === "checkbox" && (
          <div className="flex flex-col gap-2.5">
            {visibleCheckboxOptions.map((opt) => (
              <Checkbox
                key={opt.value}
                checked={group.selectedValues.includes(opt.value)}
                disabled={group.disabled || opt.disabled}
                onChange={() => group.onToggle(opt.value)}
                label={
                  <span className="inline-flex items-baseline gap-1.5">
                    <span>{opt.label}</span>
                    {opt.count !== undefined && (
                      <span className="text-[12px] font-normal text-[var(--ph-color-text-secondary)]">
                        ({opt.count})
                      </span>
                    )}
                  </span>
                }
              />
            ))}

            {hasMoreOptions && (
              <button
                type="button"
                onClick={() => setShowAll((prev) => !prev)}
                className="mt-0.5 w-fit text-[13px] font-semibold text-[var(--ph-color-slate-blue)] hover:text-[var(--ph-color-midnight-navy)] hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)] cursor-pointer"
              >
                {showAll ? "Show less" : "Show more"}
              </button>
            )}
          </div>
        )}

        {group.type === "radio" && (
          <RadioGroup
            name={group.name}
            value={group.value}
            onChange={group.onChange}
            options={group.options.map((opt) => ({
              ...opt,
              disabled: group.disabled || opt.disabled,
            }))}
          />
        )}

        {group.type === "select" && (
          <div>
            <label htmlFor={selectId} className="sr-only">
              {group.title}
            </label>
            <Select
              id={selectId}
              value={group.value}
              disabled={group.disabled}
              placeholder={group.placeholder}
              options={group.options}
              onChange={(event) => group.onChange(event.target.value)}
            />
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * Reusable Directory & Catalogue Filter Sidebar (`PUB-04`, `PUB-06`).
 * Reuses `PH-FE-001` Card, Checkbox, RadioGroup, Select, and Button primitives,
 * supporting collapsible sections, Show more/less, and honest unavailable notes (`CONFLICT-16`).
 */
export function PublicFilterSidebar({
  title = "Filters",
  subtitle,
  groups,
  onClearAll,
  onApply,
  clearLabel = "Clear All",
  applyLabel = "Apply Filters",
  embedded = false,
  className,
}: PublicFilterSidebarProps) {
  const inner = (
    <div className={cn("flex flex-col", className)}>
      {!embedded && (
        <div className="border-b border-[var(--ph-color-border)] pb-4">
          <div className="flex items-center gap-2 text-[var(--ph-color-midnight-navy)]">
            <SlidersHorizontal className="h-4 w-4 shrink-0" aria-hidden="true" />
            <h2 className="font-[family-name:var(--ph-font-display)] text-[17px] font-bold">
              {title}
            </h2>
          </div>
          {subtitle && (
            <p className="mt-1 text-[13px] text-[var(--ph-color-text-secondary)]">
              {subtitle}
            </p>
          )}
        </div>
      )}

      <div className={cn(!embedded && "pt-2")}>
        {groups.map((group) => (
          <FilterGroupSection key={group.id} group={group} />
        ))}
      </div>

      {(onClearAll || onApply) && (
        <div className="mt-5 flex flex-wrap items-center gap-2.5 border-t border-[var(--ph-color-border)] pt-4">
          {onClearAll && (
            <Button
              type="button"
              variant="outline"
              size="md"
              onClick={onClearAll}
              className="flex-1 rounded-full min-h-[42px]"
            >
              {clearLabel}
            </Button>
          )}
          {onApply && (
            <Button
              type="button"
              variant="primary"
              size="md"
              onClick={onApply}
              className="flex-1 rounded-full min-h-[42px]"
            >
              {applyLabel}
            </Button>
          )}
        </div>
      )}
    </div>
  );

  if (embedded) {
    return inner;
  }

  return (
    <Card surface="white" padding="md" elevated={false}>
      {inner}
    </Card>
  );
}
