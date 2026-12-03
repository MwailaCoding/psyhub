import React from "react";
import { Container } from "@/components/layout/Container";
import {
  Breadcrumbs,
  type BreadcrumbItem,
} from "@/components/ui/Breadcrumbs";
import { cn } from "@/lib/utils/cn";

export interface PublicBreadcrumbBarProps {
  items: BreadcrumbItem[];
  className?: string;
}

/**
 * Public Website Breadcrumb Bar (`PUB-05`, `PUB-07`).
 * Reuses PH-FE-001 `Breadcrumbs` primitive inside standard page container gutters.
 */
export function PublicBreadcrumbBar({
  items,
  className,
}: PublicBreadcrumbBarProps) {
  return (
    <div
      className={cn(
        "w-full border-b border-[var(--ph-color-border)] bg-[var(--ph-color-pearl)] py-3",
        className,
      )}
    >
      <Container>
        <Breadcrumbs items={items} />
      </Container>
    </div>
  );
}
