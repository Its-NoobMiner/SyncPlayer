"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { emptyRelease, labels, Platform, platforms, Release, ReleaseState, variants } from "../release";

const endpoint = "/preview/api/workspace";
const icons = { windows: "▦", android: "◉", web: "◎" };
const formatDate = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Tehran" });

export default function Admin() {
  const [data, setData] = useState<ReleaseState | null>(null);
  const [platform, setPlatform] = useState<Platform>("windows");
  const [form, setForm] = useState<Release>(() => emptyRelease("windows"));
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [showPreview, setShowPreview] = useState(false);
  const [previewLanguage, setPreviewLanguage] = useState<"en" | "fa">("en");
  const [confirm, setConfirm] = useState<"published" | "withdrawn" | null>(null);

  function restore(state: ReleaseState, selected: Platform) {
    setData(state); setForm(state.drafts[selected] ?? emptyRelease(selected));
  }
  useEffect(() => {
    const controller = new AbortController();
    fetch(endpoint, { signal: controller.signal, cache: "no-store" }).then(async response => {
      if (response.ok) restore(await response.json(), "windows");
      else if (response.status !== 401) setError("The preview workspace is unavailable.");
    }).catch(() => {
      if (!controller.signal.aborted) setError("The preview workspace is unavailable.");
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, []);

  async function submit(payload: object, finish: (response: ReleaseState) => void) {
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await fetch(endpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      const result = await response.json();
      if (!response.ok) {
        if (response.status === 401 && data) setData(null);
        setError(result.error ?? "The request failed."); return;
      }
      finish(result);
    } catch { setError("The workspace could not be reached. Try again."); }
    finally { setBusy(false); }
  }

  function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    void submit({ action: "login", username: fields.get("username"), password: fields.get("password") }, state => restore(state, platform));
  }
  function select(selected: Platform) {
    if (!data || busy) return;
    setPlatform(selected); setForm(data.drafts[selected] ?? emptyRelease(selected)); setError(""); setNotice(""); setConfirm(null);
  }
  function save(action: "saved" | "published" | "withdrawn") {
    setConfirm(null);
    void submit({ action, platform, release: form }, state => {
      restore(state, platform);
      setNotice({ saved: "Draft saved.", published: "Published in the preview.", withdrawn: "Withdrawn from the preview." }[action]);
    });
  }
  function asset(key: string, part: "url" | "sha256", value: string) {
    setForm(previous => ({ ...previous, assets: { ...previous.assets, [key]: { ...previous.assets[key], [part]: value } } }));
  }

  if (!data) return <main className="login-shell shell">
    <Link className="brand" href="/"><span className="mark" aria-hidden>▶</span>SyncPlayer</Link>
    <div className="login-layout">
      <section className="login-title"><p className="eyebrow">SYNCPLAYER / RELEASE STUDIO</p><h1>Ship the next version.</h1><p className="lede">Manage updates for Windows, Android and the web from one workspace. This preview uses its own release data.</p></section>
      <form className="panel login-card" onSubmit={signIn}>
        <h2>Sign in</h2><p className="muted">Use your preview account.</p>
        <label>Username<input name="username" autoComplete="username" maxLength={100} required/></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" maxLength={256} required/></label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="button primary" disabled={busy || loading}>{loading ? "Checking session…" : busy ? "Signing in…" : "Sign in"}</button>
      </form>
    </div>
  </main>;

  const live = data.published[platform];
  return <main className="studio">
    <aside className="sidebar">
      <Link className="brand" href="/"><span className="mark" aria-hidden>▶</span>SyncPlayer</Link>
      <p className="eyebrow section-title">PLATFORMS</p>
      <nav aria-label="Release platforms">
        {platforms.map(key => <button key={key} type="button" disabled={busy} aria-current={key === platform ? "page" : undefined} onClick={() => select(key)}><span aria-hidden>{icons[key]}</span>{labels[key]}{data.published[key] && <i aria-label="Published"/>}</button>)}
      </nav>
      <a className="external" href="https://github.com/Its-NoobMiner/SyncPlayer/releases" target="_blank" rel="noreferrer">GitHub Releases ↗</a>
    </aside>
    <div className="workspace">
      <header className="workspace-header">
        <div><p className="eyebrow">PREVIEW WORKSPACE</p><h1>Release studio</h1></div>
        <button type="button" className="button" disabled={busy} onClick={() => void submit({action: "logout"}, () => {setData(null);setShowPreview(false);})}>Sign out</button>
      </header>
      <section className="status-strip" aria-label="Platform release status">
        {platforms.map(key => <button type="button" key={key} className="status-card" disabled={busy} onClick={() => select(key)}>
          <span>{labels[key]}</span><strong>{data.published[key]?.version || "—"}</strong><small>{data.published[key] ? "Published in preview" : data.drafts[key] ? "Draft saved" : "No release"}</small>
        </button>)}
      </section>
      <div className="workspace-grid">
        <form className="panel editor" onSubmit={event => {event.preventDefault();save("saved");}}>
          <div className="panel-heading"><div><h2>{labels[platform]} release</h2><p className="muted">{live ? "Published preview · " + live.version : "No published preview"}</p></div><span className="pill">{form.minimum ? "Required" : "Optional"}</span></div>
          <div className="field-row">
            <label>Release version<input placeholder="1.11.1" value={form.version} required onChange={event => setForm({...form, version:event.target.value})}/></label>
            <label>Minimum supported version<input placeholder="None" value={form.minimum} onChange={event => setForm({...form, minimum:event.target.value})}/></label>
          </div>
          <label className="check"><input type="checkbox" checked={form.security} onChange={event => setForm({...form, security:event.target.checked})}/>Security update</label>
          {variants[platform].map(key => <fieldset key={key}><legend>{key === "apk" ? "Universal APK" : key === "installer" ? "Windows installer" : "Windows portable"}</legend>
            <label>Download URL<input type="url" value={form.assets[key].url} placeholder="https://…" onChange={event => asset(key, "url", event.target.value)}/></label>
            <label>SHA-256<input value={form.assets[key].sha256} maxLength={64} spellCheck={false} onChange={event => asset(key, "sha256", event.target.value)}/></label>
          </fieldset>)}
          <div className="field-row">
            <label>Release notes · English<textarea value={form.notes.en} maxLength={1200} onChange={event => setForm({...form, notes:{...form.notes,en:event.target.value}})}/></label>
            <label>یادداشت انتشار · فارسی<textarea dir="rtl" lang="fa" value={form.notes.fa} maxLength={1200} onChange={event => setForm({...form, notes:{...form.notes,fa:event.target.value}})}/></label>
          </div>
          {error && <p className="error" role="alert">{error}</p>}{notice && <p role="status" className="success">{notice}</p>}
          <div className="actions">
            <button type="submit" className="button" disabled={busy}>Save draft</button>
            <button type="button" className="button" onClick={() => setShowPreview(!showPreview)} aria-expanded={showPreview}>Preview alert</button>
            <button type="button" className="button primary" disabled={busy || !form.version} onClick={() => setConfirm("published")}>Publish preview</button>
            {live && <button type="button" className="button" disabled={busy} onClick={() => setConfirm("withdrawn")}>Withdraw preview</button>}
          </div>
          {confirm && <div className="confirmation" role="group" aria-label="Confirm preview change">
            <p>{confirm === "published" ? "Publish this release in the preview workspace?" : "Withdraw this release from the preview workspace?"}</p>
            <button type="button" className="button" onClick={() => setConfirm(null)}>Cancel</button>{" "}
            <button type="button" className="button primary" onClick={() => save(confirm)}>Confirm</button>
          </div>}
        </form>
        <section className="detail">
          {showPreview && <section className="panel alert-preview">
            <div className="panel-heading"><h2>Update alert</h2><div className="language"><button type="button" aria-pressed={previewLanguage === "en"} onClick={() => setPreviewLanguage("en")}>EN</button><button type="button" aria-pressed={previewLanguage === "fa"} onClick={() => setPreviewLanguage("fa")}>FA</button></div></div>
            <div className="alert-card" dir={previewLanguage === "fa" ? "rtl" : "ltr"} lang={previewLanguage}>
              <strong>{form.security ? (previewLanguage === "en" ? "Security update" : "به‌روزرسانی امنیتی") : (previewLanguage === "en" ? "Update available" : "نسخهٔ جدید آماده است")} · {form.version || "—"}</strong>
              <p>{form.notes[previewLanguage] || (previewLanguage === "en" ? "No release notes." : "یادداشت انتشار خالی است.")}</p>
              <span className="pill">{form.minimum ? (previewLanguage === "en" ? "Required below " + form.minimum : "اجباری برای نسخه‌های پایین‌تر از " + form.minimum) : (previewLanguage === "en" ? "Remind me later" : "بعداً یادآوری کن")}</span>
            </div>
          </section>}
          <section className="panel history">
            <h2>Activity</h2>
            {data.history.length === 0 ? <p className="muted">Draft and release actions appear here.</p> :
              <ol>{data.history.slice(0, 8).map((item, index) => <li key={item.at + index}><strong>{labels[item.platform]} · {item.version}</strong><span>{item.action} · {formatDate.format(new Date(item.at))}</span></li>)}</ol>}
          </section>
        </section>
      </div>
    </div>
  </main>;
}
