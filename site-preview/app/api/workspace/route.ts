import { NextRequest, NextResponse } from "next/server";
import { createHmac, randomBytes, scryptSync, timingSafeEqual } from "node:crypto";
import { readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { emptyRelease, platforms, History, ReleaseState, Platform, variants } from "../../release";

export const dynamic = "force-dynamic";
const cookie = "syncplayer_preview_session";
const lifetime = 8 * 60 * 60;
const attempts: number[] = [];
let activeSession = "";
const version = /^(?:0|[1-9]\d{0,3})(?:\.(?:0|[1-9]\d{0,3})){2}$/;
const noCache = { "Cache-Control": "no-store" };

function config() {
  const { PREVIEW_USER, PREVIEW_SALT, PREVIEW_PASSWORD_HASH, PREVIEW_SESSION_KEY, PREVIEW_ORIGIN, STATE_DIRECTORY } = process.env;
  if (!PREVIEW_USER || !PREVIEW_SALT || !PREVIEW_PASSWORD_HASH || !PREVIEW_SESSION_KEY || !PREVIEW_ORIGIN || !STATE_DIRECTORY)
    throw new Error("Preview environment is incomplete");
  return { user: PREVIEW_USER, salt: PREVIEW_SALT, hash: PREVIEW_PASSWORD_HASH, key: PREVIEW_SESSION_KEY, origin: PREVIEW_ORIGIN, file: join(STATE_DIRECTORY, "releases.json") };
}
function readState(file: string): ReleaseState {
  try { return JSON.parse(readFileSync(file, "utf8")) as ReleaseState; }
  catch (error) {
    if ((error as NodeJS.ErrnoException).code !== "ENOENT") throw error;
    return { drafts: {}, published: {}, history: [] };
  }
}
function sign(value: string, key: string) { return createHmac("sha256", key).update(value).digest("hex"); }
function authenticated(request: NextRequest, key: string) {
  const token = request.cookies.get(cookie)?.value;
  if (!token || token !== activeSession) return false;
  const [nonce, expires, mac] = token.split(".");
  if (!nonce || !mac || !/^[a-f0-9]{64}$/.test(mac) || !(Number(expires) > Date.now())) return false;
  return timingSafeEqual(Buffer.from(mac, "hex"), Buffer.from(sign(nonce + "." + expires, key), "hex"));
}
function json(value: object, status = 200) { return NextResponse.json(value, { status, headers: noCache }); }
function object(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
}
function field(value: unknown) { return typeof value === "string" ? value.trim() : ""; }
function keyFor(value: string) { return value.split(".").reduce((total, part) => total * 10000 + Number(part), 0); }

export async function GET(request: NextRequest) {
  const { key, file } = config();
  return authenticated(request, key) ? json(readState(file)) : json({ error: "Sign in to continue." }, 401);
}

export async function POST(request: NextRequest) {
  const { user, salt, hash, key, origin, file } = config();
  if (request.headers.get("origin") !== origin || request.headers.get("content-type")?.split(";")[0] !== "application/json")
    return json({ error: "Request origin is invalid." }, 403);
  const content = await request.text();
  if (Buffer.byteLength(content) > 24_000) return json({ error: "Request is too large." }, 413);
  let body: Record<string, unknown>;
  try { body = object(JSON.parse(content)); }
  catch { return json({ error: "Invalid request." }, 400); }
  const { action } = body;
  const secure = origin.startsWith("https:");
  if (action === "login") {
    while (attempts.length && attempts[0] < Date.now() - 300_000) attempts.shift();
    if (attempts.length >= 8) return json({ error: "Too many attempts. Try again in five minutes." }, 429);
    const password = typeof body.password === "string" && body.password.length <= 256 ? body.password : "";
    const digest = scryptSync(password, Buffer.from(salt, "hex"), 64);
    if (!timingSafeEqual(digest, Buffer.from(hash, "hex")) || field(body.username).toLowerCase() !== user) {
      attempts.push(Date.now());
      return json({ error: "Username or password is incorrect." }, 401);
    }
    attempts.length = 0;
    const value = randomBytes(24).toString("hex") + "." + (Date.now() + lifetime * 1000);
    const response = json(readState(file));
    activeSession = value + "." + sign(value, key);
    response.cookies.set(cookie, activeSession, { secure, httpOnly: true, sameSite: "strict", maxAge: lifetime, path: "/preview" });
    return response;
  }
  if (!authenticated(request, key)) return json({ error: "Sign in to continue." }, 401);
  if (action === "logout") {
    activeSession = "";
    const response = json({ signedOut: true });
    response.cookies.set(cookie, "", { secure, httpOnly: true, sameSite: "strict", maxAge: 0, path: "/preview" });
    return response;
  }
  const platform = body.platform as Platform;
  if (!platforms.includes(platform) || (action !== "saved" && action !== "published" && action !== "withdrawn"))
    return json({ error: "Choose a valid platform and action." }, 400);
  const state = readState(file);
  const release = emptyRelease(platform);
  if (action === "withdrawn") {
    release.version = state.published[platform]?.version ?? "";
    if (!release.version) return json({ error: "This platform has no published preview." }, 400);
    delete state.published[platform];
  } else {
    const form = object(body.release), notes = object(form.notes), assets = object(form.assets);
    release.version = field(form.version);
    release.minimum = field(form.minimum);
    release.security = form.security === true;
    release.notes = { en: field(notes.en), fa: field(notes.fa) };
    if (!version.test(release.version) || (release.minimum && (!version.test(release.minimum) || keyFor(release.minimum) > keyFor(release.version))))
      return json({ error: "Use X.Y.Z versions. The minimum must be at or below the release version." }, 400);
    if (Object.values(release.notes).some(note => note.length > 1200)) return json({ error: "Keep each release note under 1,200 characters." }, 400);
    for (const variant of variants[platform]) {
      const asset = object(assets[variant]), url = field(asset.url), sha256 = field(asset.sha256).toLowerCase();
      const suffix = variant === "apk" ? "\\.apk" : "\\.exe";
      const pattern = new RegExp("^https://(?:github\\.com/Its-NoobMiner/SyncPlayer/releases/download/[\\w.-]+/|web\\.sync\\.sculkmc\\.ir/downloads/)SyncPlayer-[\\w.-]+" + suffix + "$");
      if (((url || action === "published") && (url.length > 500 || !pattern.test(url))) ||
          ((sha256 || action === "published") && !/^[a-f0-9]{64}$/.test(sha256)))
        return json({ error: "Use official SyncPlayer links and matching SHA-256 values." }, 400);
      release.assets[variant] = { url, sha256 };
    }
    state.drafts[platform] = release;
    if (action === "published") state.published[platform] = release;
  }
  const entry: History = { platform, action, version: release.version, at: new Date().toISOString() };
  state.history = [entry, ...state.history].slice(0, 40);
  const temp = file + ".tmp";
  writeFileSync(temp, JSON.stringify(state), { mode: 0o600 });
  renameSync(temp, file);
  return json(state);
}
