import React, { useId } from "react";
import { cn } from "@/lib/utils/cn";

export interface CheckboxProps
  extends Omit<React.InputHTMLAttributes<HTMLInputElement>, "type"> {
  label: React.ReactNode;
  description?: string;
  hasError?: boolean;
}

export const Checkbox = React.forwardRef<HTMLInputElement, CheckboxProps>(
  function Checkbox(
    { id, label, description, hasError = false, className, ...props },
    ref,
  ) {
    const generatedId = useId();
    const inputId = id ?? generatedId;

    return (
      <label
        htmlFor={inputId}
        className={cn(
          "flex items-start gap-3 cursor-pointer select-none",
          props.disabled && "cursor-not-allowed opacity-65",
          className,
        )}
      >
        <input
          ref={ref}
          id={inputId}
          type="checkbox"
          aria-invalid={hasError || undefined}
          className={cn(
            "mt-0.5 h-4 w-4 shrink-0 rounded-[4px] border border-[var(--ph-ui-input-border)] accent-[var(--ph-color-midnight-navy)]",
            "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]",
          )}
          {...props}
        />
        <span className="flex flex-col">
          <span className="text-[14px] font-medium text-[var(--ph-color-text-primary)] leading-5">
            {label}
          </span>
          {description && (
            <span className="text-[13px] text-[var(--ph-color-text-secondary)] leading-5">
              {description}
            </span>
          )}
        </span>
      </label>
    );
  },
);
