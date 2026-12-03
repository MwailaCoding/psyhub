"use client";

import React, { useId, useState } from "react";
import { Search, X } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/utils/cn";

export interface PublicSearchBarProps {
  value?: string;
  defaultValue?: string;
  onChange?: (value: string) => void;
  onSubmit: (query: string) => void;
  onClear?: () => void;
  placeholder?: string;
  label?: string;
  buttonLabel?: string;
  loading?: boolean;
  className?: string;
}

/**
 * Elevated pill search bar matching `PUB-04`, `PUB-06`, and `PUB-09` (`CONFLICT-11`).
 * Uses `>= 16px` input text to avoid iOS Safari auto-zoom and >= 44px touch targets.
 */
export function PublicSearchBar({
  value,
  defaultValue = "",
  onChange,
  onSubmit,
  onClear,
  placeholder = "Search...",
  label = "Search",
  buttonLabel = "Search",
  loading = false,
  className,
}: PublicSearchBarProps) {
  const inputId = useId();
  const [internalValue, setInternalValue] = useState(defaultValue);
  const isControlled = value !== undefined;
  const currentValue = isControlled ? value : internalValue;

  const updateValue = (next: string) => {
    if (!isControlled) {
      setInternalValue(next);
    }
    onChange?.(next);
  };

  const handleFormSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    onSubmit(currentValue.trim());
  };

  const handleClear = () => {
    updateValue("");
    onClear?.();
  };

  return (
    <form
      role="search"
      onSubmit={handleFormSubmit}
      className={cn(
        "flex w-full flex-col gap-2 rounded-[var(--ph-radius-xl)] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-2 shadow-[var(--ph-ui-shadow-md)] sm:flex-row sm:items-center sm:rounded-full sm:pl-4",
        className,
      )}
    >
      <div className="flex min-w-0 flex-1 items-center gap-2.5 px-2 sm:px-0">
        <Search
          className="h-5 w-5 shrink-0 text-[var(--ph-color-slate-blue)]"
          aria-hidden="true"
        />
        <label htmlFor={inputId} className="sr-only">
          {label}
        </label>
        <input
          id={inputId}
          type="search"
          value={currentValue}
          onChange={(event) => updateValue(event.target.value)}
          placeholder={placeholder}
          className="h-11 w-full min-w-0 bg-transparent text-[16px] text-[var(--ph-color-text-primary)] placeholder:text-[var(--ph-color-text-secondary)] focus:outline-none [&::-webkit-search-cancel-button]:hidden"
        />
        {currentValue.length > 0 && (
          <button
            type="button"
            onClick={handleClear}
            aria-label="Clear search"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-[var(--ph-color-text-secondary)] transition-colors hover:bg-[var(--ph-color-surface-muted)] hover:text-[var(--ph-color-midnight-navy)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)] cursor-pointer"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        )}
      </div>

      <Button
        type="submit"
        variant="primary"
        size="lg"
        loading={loading}
        className="min-h-[44px] shrink-0 rounded-full px-6"
      >
        {buttonLabel}
      </Button>
    </form>
  );
}
