import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Merge conditional class names cleanly without Tailwind utility collisions. */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
