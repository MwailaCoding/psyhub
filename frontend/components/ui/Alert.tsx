import React from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Info,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils/cn";

export type AlertVariant = "info" | "success" | "warning" | "error";

export interface AlertProps extends React.HTMLAttributes<HTMLDivElement> {
  variant?: AlertVariant;
  title?: string;
  onDismiss?: () => void;
}

const ALERT_STYLES: Record<
  AlertVariant,
  { container: string; icon: React.ReactNode }
> = {
  info: {
    container:
      "bg-[var(--ph-ui-info-bg)] border-[var(--ph-ui-info-border)] text-[var(--ph-ui-info-text)]",
    icon: <Info className="h-5 w-5 shrink-0" aria-hidden="true" />,
  },
  success: {
    container:
      "bg-[var(--ph-ui-success-bg)] border-[var(--ph-ui-success-border)] text-[var(--ph-ui-success-text)]",
    icon: <CheckCircle2 className="h-5 w-5 shrink-0" aria-hidden="true" />,
  },
  warning: {
    container:
      "bg-[var(--ph-ui-warning-bg)] border-[var(--ph-ui-warning-border)] text-[var(--ph-ui-warning-text)]",
    icon: <AlertTriangle className="h-5 w-5 shrink-0" aria-hidden="true" />,
  },
  error: {
    container:
      "bg-[var(--ph-ui-error-bg)] border-[var(--ph-ui-error-border)] text-[var(--ph-ui-error-text)]",
    icon: <AlertCircle className="h-5 w-5 shrink-0" aria-hidden="true" />,
  },
};

export function Alert({
  variant = "info",
  title,
  onDismiss,
  className,
  children,
  ...props
}: AlertProps) {
  const style = ALERT_STYLES[variant];
  const role = variant === "error" || variant === "warning" ? "alert" : "status";

  return (
    <div
      role={role}
      className={cn(
        "flex items-start gap-3 rounded-[var(--ph-radius-md)] border p-4 text-[14px]",
        style.container,
        className,
      )}
      {...props}
    >
      <span className="mt-0.5">{style.icon}</span>
      <div className="flex-1 min-w-0">
        {title && (
          <p className="font-[family-name:var(--ph-font-display)] font-semibold leading-snug">
            {title}
          </p>
        )}
        <div className={cn(title && "mt-1", "leading-relaxed")}>{children}</div>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss alert"
          className="rounded-[var(--ph-radius-sm)] p-1 opacity-75 hover:opacity-100 focus-visible:outline-2 focus-visible:outline-[var(--ph-ui-focus-ring)] cursor-pointer"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      )}
    </div>
  );
}
