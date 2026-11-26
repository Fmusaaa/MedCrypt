const number = new Intl.NumberFormat("id-ID");

export const fmtInt = (value: number) => number.format(Math.round(value));

export function fmtNum(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat("id-ID", { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
}

export function fmtBytes(value: number): string {
  if (value < 1024) return `${fmtInt(value)} B`;
  if (value < 1024 * 1024) return `${fmtNum(value / 1024, 1)} KB`;
  return `${fmtNum(value / (1024 * 1024), 2)} MB`;
}

export function fmtPsnr(value: number | null): string {
  return value === null ? "∞ (identik)" : `${fmtNum(value, 2)} dB`;
}

export function fmtSeconds(value: number): string {
  return value < 1 ? `${fmtInt(value * 1000)} ms` : `${fmtNum(value, 2)} s`;
}
