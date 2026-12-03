"use client";

import { useCallback, useState } from "react";
import { generateCorrelationId } from "@/lib/utils/correlation";

export function useCorrelationId(initial?: string) {
  const [correlationId, setCorrelationId] = useState<string>(
    () => initial ?? generateCorrelationId(),
  );

  const regenerate = useCallback(() => {
    const next = generateCorrelationId();
    setCorrelationId(next);
    return next;
  }, []);

  return { correlationId, regenerate };
}
