import React from "react";
import { cn } from "@/lib/utils/cn";

export interface GridProps extends React.HTMLAttributes<HTMLDivElement> {
  cols?: 1 | 2 | 3 | 4;
  gap?: "3" | "4" | "5" | "6" | "8";
}

const COLS_MAP: Record<NonNullable<GridProps["cols"]>, string> = {
  1: "grid-cols-1",
  2: "grid-cols-1 md:grid-cols-2",
  3: "grid-cols-1 sm:grid-cols-2 lg:grid-cols-3",
  4: "grid-cols-1 sm:grid-cols-2 lg:grid-cols-4",
};

const GAP_MAP: Record<NonNullable<GridProps["gap"]>, string> = {
  "3": "gap-3",
  "4": "gap-4",
  "5": "gap-5",
  "6": "gap-6",
  "8": "gap-8",
};

export function Grid({
  cols = 3,
  gap = "6",
  className,
  children,
  ...props
}: GridProps) {
  return (
    <div className={cn("grid", COLS_MAP[cols], GAP_MAP[gap], className)} {...props}>
      {children}
    </div>
  );
}
