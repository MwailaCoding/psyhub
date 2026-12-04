/**
 * Shared public-website formatting & label helpers (`PUB-04`–`PUB-07`).
 * Prevents duplicate parsing/formatting logic across directory & detail views.
 */

export function parseProfessionalDisplay(professionalTitle?: string | null): {
  displayName: string;
  roleSubtitle: string | null;
} {
  const raw = (professionalTitle ?? "").trim();
  if (!raw) {
    return { displayName: "Verified Professional", roleSubtitle: null };
  }

  for (const separator of [" — ", " – ", " - "]) {
    const idx = raw.indexOf(separator);
    if (idx > 0) {
      return {
        displayName: raw.slice(0, idx).trim(),
        roleSubtitle: raw.slice(idx + separator.length).trim() || null,
      };
    }
  }

  return { displayName: raw, roleSubtitle: null };
}

export function formatMoney(
  amount: string | number | null | undefined,
  currency: string = "KES",
): string | null {
  if (amount === null || amount === undefined || amount === "") {
    return null;
  }
  const numeric = typeof amount === "number" ? amount : Number.parseFloat(amount);
  if (!Number.isFinite(numeric)) {
    return `${currency} ${String(amount)}`;
  }
  if (numeric === 0) {
    return "Free";
  }
  const formatted = new Intl.NumberFormat("en-KE", {
    maximumFractionDigits: Number.isInteger(numeric) ? 0 : 2,
    minimumFractionDigits: Number.isInteger(numeric) ? 0 : 2,
  }).format(numeric);
  return `${currency} ${formatted}`;
}

export function formatProgrammeDifficulty(level?: string | null): string {
  switch ((level ?? "").toLowerCase()) {
    case "beginner":
      return "Beginner";
    case "intermediate":
      return "Intermediate";
    case "advanced":
      return "Advanced";
    case "all_levels":
      return "All levels";
    default:
      return level ? level.replace(/_/g, " ") : "Self-paced";
  }
}

export function formatDurationSeconds(seconds?: number | null): string | null {
  if (!seconds || seconds <= 0) return null;
  const mins = Math.round(seconds / 60);
  if (mins < 60) {
    return `${mins} min`;
  }
  const hrs = Math.floor(mins / 60);
  const rem = mins % 60;
  return rem > 0 ? `${hrs}h ${rem}m` : `${hrs}h`;
}
