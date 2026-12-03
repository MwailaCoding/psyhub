import React from "react";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils/cn";

export type ButtonVariant =
  | "primary"
  | "secondary"
  | "outline"
  | "ghost"
  | "destructive";

export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  fullWidth?: boolean;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-[var(--ph-color-midnight-navy)] text-[var(--ph-color-surface-white)] border border-transparent hover:bg-[#132C52] active:bg-[#08172E]",
  secondary:
    "bg-[var(--ph-color-slate-blue)] text-[var(--ph-color-surface-white)] border border-transparent hover:bg-[#264161] active:bg-[#1E344F]",
  outline:
    "bg-[var(--ph-color-surface-white)] text-[var(--ph-color-midnight-navy)] border border-[var(--ph-ui-input-border)] hover:bg-[var(--ph-color-pearl)] hover:border-[var(--ph-color-midnight-navy)]",
  ghost:
    "bg-transparent text-[var(--ph-color-slate-blue)] border border-transparent hover:bg-[var(--ph-color-surface-muted)] hover:text-[var(--ph-color-midnight-navy)]",
  destructive:
    "bg-[var(--ph-ui-destructive-bg)] text-[var(--ph-ui-destructive-text)] border border-transparent hover:bg-[var(--ph-ui-destructive-hover)]",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "h-9 px-3 text-[13px] rounded-[var(--ph-radius-sm)] gap-1.5",
  md: "h-10 px-4 text-[14px] rounded-[var(--ph-radius-md)] gap-2",
  lg: "h-12 px-6 text-[15px] rounded-[var(--ph-radius-md)] gap-2.5",
};

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  function Button(
    {
      variant = "primary",
      size = "md",
      loading = false,
      disabled,
      fullWidth = false,
      leftIcon,
      rightIcon,
      type = "button",
      className,
      children,
      ...props
    },
    ref,
  ) {
    const isDisabled = disabled || loading;

    return (
      <button
        ref={ref}
        type={type}
        disabled={isDisabled}
        aria-busy={loading || undefined}
        className={cn(
          "inline-flex items-center justify-center font-[family-name:var(--ph-font-body)] font-semibold transition-colors duration-150 cursor-pointer",
          "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ph-ui-focus-ring)]",
          "disabled:opacity-55 disabled:cursor-not-allowed",
          VARIANT_CLASSES[variant],
          SIZE_CLASSES[size],
          fullWidth && "w-full",
          className,
        )}
        {...props}
      >
        {loading ? (
          <Loader2 className="h-4 w-4 animate-spin shrink-0" aria-hidden="true" />
        ) : (
          leftIcon && <span className="inline-flex shrink-0">{leftIcon}</span>
        )}
        <span>{children}</span>
        {!loading && rightIcon && (
          <span className="inline-flex shrink-0">{rightIcon}</span>
        )}
      </button>
    );
  },
);
