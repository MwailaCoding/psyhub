import React from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import { cn } from "@/lib/utils/cn";
import { Button } from "./Button";

export interface ErrorStateProps {
  title?: string;
  message: string;
  errorCode?: string;
  correlationId?: string;
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}

export function ErrorState({
  title = "Unable to complete request",
  message,
  errorCode,
  correlationId,
  onRetry,
  retryLabel = "Try again",
  className,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col items-start gap-3 rounded-[var(--ph-radius-lg)] border border-[var(--ph-ui-error-border)] bg-[var(--ph-ui-error-bg)] p-6 text-[var(--ph-ui-error-text)]",
        className,
      )}
    >
      <div className="flex items-start gap-3">
        <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
        <div>
          <h3 className="font-[family-name:var(--ph-font-display)] text-[16px] font-semibold">
            {title}
          </h3>
          <p className="mt-1 text-[14px] leading-relaxed">{message}</p>
          {(errorCode || correlationId) && (
            <div className="mt-2 flex flex-wrap gap-3 text-xs opacity-90">
              {errorCode && (
                <span>
                  Code: <code className="font-mono font-semibold">{errorCode}</code>
                </span>
              )}
              {correlationId && (
                <span>
                  Correlation ID:{" "}
                  <code className="font-mono font-semibold">{correlationId}</code>
                </span>
              )}
            </div>
          )}
        </div>
      </div>

      {onRetry && (
        <Button
          variant="outline"
          size="sm"
          onClick={onRetry}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
        >
          {retryLabel}
        </Button>
      )}
    </div>
  );
}
