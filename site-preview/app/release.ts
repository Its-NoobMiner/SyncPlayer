export const platforms = ["windows", "android", "web"] as const;
export type Platform = typeof platforms[number];
export const labels: Record<Platform, string> = { windows: "Windows", android: "Android", web: "Web" };
export const variants = { windows: ["installer", "portable"], android: ["apk"], web: [] } as const;

export type Asset = { url: string; sha256: string };
export type Release = {
  version: string; minimum: string; security: boolean;
  notes: { en: string; fa: string };
  assets: Record<string, Asset>;
};
export type History = { platform: Platform; action: "saved" | "published" | "withdrawn"; version: string; at: string };
export type ReleaseState = {
  drafts: Partial<Record<Platform, Release>>;
  published: Partial<Record<Platform, Release>>;
  history: History[];
};

export function emptyRelease(platform: Platform): Release {
  const assets = Object.fromEntries(variants[platform].map(key => [key, { url: "", sha256: "" }]));
  return { version: "", minimum: "", security: false, notes: { en: "", fa: "" }, assets };
}
