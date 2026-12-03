import React from "react";
import { cn } from "@/lib/utils/cn";

export interface RadioOption {
  value: string;
  label: string;
  description?: string;
  disabled?: boolean;
}

export interface RadioGroupProps {
  name: string;
  legend?: string;
  value?: string;
  onChange?: (value: string) => void;
  options: RadioOption[];
  orientation?: "vertical" | "horizontal";
  className?: string;
}

export function RadioGroup({
  name,
  legend,
  value,
  onChange,
  options,
  orientation = "vertical",
  className,
}: RadioGroupProps) {
  return (
    <fieldset className={cn("border-0 p-0 m-0", className)}>
      {legend && (
        <legend className="mb-2 text-[14px] font-semibold text-[var(--ph-color-midnight-navy)]">
          {legend}
        </legend>
      )}
      <div
        className={cn(
          "flex",
          orientation === "vertical" ? "flex-col gap-2.5" : "flex-row flex-wrap gap-5",
        )}
      >
        {options.map((opt) => {
          const checked = value !== undefined ? value === opt.value : undefined;
          return (
            <label
              key={opt.value}
              className={cn(
                "flex items-start gap-2.5 cursor-pointer select-none",
                opt.disabled && "cursor-not-allowed opacity-60",
              )}
            >
              <input
                type="radio"
                name={name}
                value={opt.value}
                checked={checked}
                disabled={opt.disabled}
                onChange={() => onChange?.(opt.value)}
                className="mt-0.5 h-4 w-4 shrink-0 border border-[var(--ph-ui-input-border)] accent-[var(--ph-color-midnight-navy)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]"
              />
              <span className="flex flex-col">
                <span className="text-[14px] font-medium text-[var(--ph-color-text-primary)] leading-5">
                  {opt.label}
                </span>
                {opt.description && (
                  <span className="text-[13px] text-[var(--ph-color-text-secondary)] leading-5">
                    {opt.description}
                  </span>
                )}
              </span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
