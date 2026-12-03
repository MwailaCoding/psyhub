import React from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils/cn";

export interface SelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

export interface SelectProps
  extends React.SelectHTMLAttributes<HTMLSelectElement> {
  hasError?: boolean;
  options?: SelectOption[];
  placeholder?: string;
}

export const Select = React.forwardRef<HTMLSelectElement, SelectProps>(
  function Select(
    { hasError = false, options, placeholder, className, children, ...props },
    ref,
  ) {
    return (
      <div className="relative">
        <select
          ref={ref}
          aria-invalid={hasError || props["aria-invalid"] || undefined}
          className={cn(
            "w-full h-10 appearance-none rounded-[var(--ph-radius-sm)] bg-[var(--ph-color-surface-white)] pl-3 pr-9 text-[15px] text-[var(--ph-color-text-primary)]",
            "border transition-colors duration-150",
            "focus:outline-none focus:ring-2 focus:ring-[var(--ph-ui-focus-ring)] focus:border-[var(--ph-ui-focus-ring)]",
            "disabled:bg-[var(--ph-color-surface-muted)] disabled:cursor-not-allowed disabled:opacity-70",
            hasError
              ? "border-[var(--ph-ui-error-text)]"
              : "border-[var(--ph-ui-input-border)] hover:border-[var(--ph-ui-input-border-hover)]",
            className,
          )}
          {...props}
        >
          {placeholder && (
            <option value="" disabled>
              {placeholder}
            </option>
          )}
          {options
            ? options.map((opt) => (
                <option key={opt.value} value={opt.value} disabled={opt.disabled}>
                  {opt.label}
                </option>
              ))
            : children}
        </select>
        <ChevronDown
          className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--ph-color-text-secondary)]"
          aria-hidden="true"
        />
      </div>
    );
  },
);
