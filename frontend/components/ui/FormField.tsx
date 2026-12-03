import React, { useId } from "react";
import { cn } from "@/lib/utils/cn";

export interface FormFieldControlMeta {
  id: string;
  describedBy?: string;
  hasError: boolean;
}

export interface FormFieldProps {
  label: string;
  htmlFor?: string;
  required?: boolean;
  hint?: string;
  error?: string;
  className?: string;
  children:
    | React.ReactNode
    | ((meta: FormFieldControlMeta) => React.ReactNode);
}

export function FormField({
  label,
  htmlFor,
  required = false,
  hint,
  error,
  className,
  children,
}: FormFieldProps) {
  const generatedId = useId();
  const fieldId = htmlFor ?? generatedId;
  const hintId = hint ? `${fieldId}-hint` : undefined;
  const errorId = error ? `${fieldId}-error` : undefined;
  const describedBy =
    [hintId, errorId].filter(Boolean).join(" ") || undefined;

  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <label
        htmlFor={fieldId}
        className="text-[14px] font-semibold text-[var(--ph-color-midnight-navy)] leading-5"
      >
        {label}
        {required && (
          <span
            className="ml-1 text-[var(--ph-ui-error-text)]"
            aria-hidden="true"
          >
            *
          </span>
        )}
      </label>

      {typeof children === "function"
        ? children({ id: fieldId, describedBy, hasError: Boolean(error) })
        : children}

      {hint && !error && (
        <p
          id={hintId}
          className="text-[13px] text-[var(--ph-color-text-secondary)] leading-5"
        >
          {hint}
        </p>
      )}
      {error && (
        <p
          id={errorId}
          role="alert"
          className="text-[13px] font-medium text-[var(--ph-ui-error-text)] leading-5"
        >
          {error}
        </p>
      )}
    </div>
  );
}
