import React from "react";
import { cn } from "@/lib/utils/cn";

export interface TextareaProps
  extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  hasError?: boolean;
}

export const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  function Textarea({ hasError = false, className, rows = 4, ...props }, ref) {
    return (
      <textarea
        ref={ref}
        rows={rows}
        aria-invalid={hasError || props["aria-invalid"] || undefined}
        className={cn(
          "w-full rounded-[var(--ph-radius-sm)] bg-[var(--ph-color-surface-white)] px-3 py-2.5 text-[15px] text-[var(--ph-color-text-primary)]",
          "border transition-colors duration-150",
          "placeholder:text-[var(--ph-color-text-secondary)]",
          "focus:outline-none focus:ring-2 focus:ring-[var(--ph-ui-focus-ring)] focus:border-[var(--ph-ui-focus-ring)]",
          "disabled:bg-[var(--ph-color-surface-muted)] disabled:cursor-not-allowed disabled:opacity-70",
          hasError
            ? "border-[var(--ph-ui-error-text)] focus:ring-[var(--ph-ui-error-text)] focus:border-[var(--ph-ui-error-text)]"
            : "border-[var(--ph-ui-input-border)] hover:border-[var(--ph-ui-input-border-hover)]",
          className,
        )}
        {...props}
      />
    );
  },
);
