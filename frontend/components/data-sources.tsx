"use client";

import { useCallback, useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { uiLocale } from "../lib/locale";

type SourceFile = { path: string; file: string | null; release: string | null; size_bytes: number | null; problem: string | null; rules?: number };
type Install = { install_id: string; status: string; step: string | null; percent: number | null; error: string | null; file: string; started_at: string; requested_by: string | null; version: string | null; checks: string[] };
type Source = {
  key: string; name: string; publisher: string; need: "REQUIRED" | "RECOMMENDED" | "OPTIONAL"; licensed: boolean; download_url: string; file_hint: string;
  files: SourceFile[]; active: { resource_id: string; name: string; version: string; since: string; predictors: string[] | null } | null; stopped?: string | null; install: Install | null;
};
type Offer = { release: string | null; error: string | null; newer: boolean; can_download: boolean; note: string | null };
type Offers = Record<string, Offer>;
type Predictor = { name: string; licensed: boolean; problem: string | null; in_use: boolean; version: string | null; licence: string | null; can_download: boolean; file_hint: string; download_url: string };
type Overview = { sources: Source[]; predictors: Predictor[]; folders: string[]; truncated: boolean; may_install: boolean; may_approve: boolean };

const RUNNING = ["WORKING", "COPYING", "CHECKING"];
const size = (bytes: number | null) => bytes == null ? "" : bytes >= 2 ** 30 ? `${(bytes / 2 ** 30).toFixed(1)} GB` : bytes >= 2 ** 20 ? `${Math.round(bytes / 2 ** 20)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;

/** Reference data without contracts or checksums to type: put the publisher's file on the server, choose it, approve it. */
export function DataSources({ onChanged }: { onChanged?: () => void }) {
  const { t } = useLanguage();
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [offers, setOffers] = useState<Offers | null>(null);
  const [asking, setAsking] = useState(false);
  async function askPublishers() {
    setAsking(true);
    try { setOffers((await apiJson("/data-sources/new-releases", { method: "POST" }) as { sources: Offers }).sources); setError(null); }
    catch (e) { setError((e as Error).message); }
    finally { setAsking(false); }
  }
  const load = useCallback(async () => {
    try { setData(await apiJson("/data-sources") as Overview); setError(null); } catch (e) { setError((e as Error).message); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  const running = data?.sources.some(s => s.install && RUNNING.includes(s.install.status));
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => void load(), 5000);
    return () => window.clearInterval(timer);
  }, [running, load]);
  if (!data) return <section className="panel">{error ? <div className="notice error-notice" role="alert">{error}</div> : <p className="muted" role="status">{t("dataSources.loading")}</p>}</section>;
  const changed = () => { setOpen(null); void load(); onChanged?.(); };
  /** A license ended, or the laboratory no longer wants a source: new analyses leave it out, earlier results and reports stay. */
  async function stopUsing(s: Source) {
    const reason = window.prompt(`${s.name}: ${t("dataSources.stopHelp")}`);
    if (reason === null) return;
    try { await apiJson(`/resources/${s.active!.resource_id}/retire`, { method: "POST", body: JSON.stringify({ reason }) }); changed(); }
    catch (e) { window.alert((e as Error).message); }
  }
  return <section className="panel data-sources" aria-label={t("dataSources.title")}>
    <div className="panel-head"><p className="muted">{t("dataSources.help")}</p><div className="actions-row"><button type="button" className="secondary" onClick={() => void load()}>{t("dataSources.lookAgain")}</button>
      {data.may_install && <button type="button" className="secondary" disabled={asking} onClick={() => void askPublishers()}>{t(asking ? "dataSources.asking" : "dataSources.askPublishers")}</button>}</div></div>
    {offers && !data.sources.some(s => offers[s.key]?.newer) && <p className="notice" role="status">{t(Object.values(offers).filter(o => !o.note).every(o => o.error) ? "dataSources.publishersNotReached" : Object.values(offers).some(o => o.error) ? "dataSources.nothingNewerSoFar" : "dataSources.nothingNewer")}</p>}
    <p className="muted">{t("dataSources.folder")} {data.folders.map((f, i) => <span key={f}>{i > 0 && ", "}<code>{f}</code></span>)}</p>
    {!data.folders.length && <div className="notice error-notice" role="alert">{t("dataSources.noFolder")}</div>}
    {data.truncated && <div className="notice">{t("dataSources.truncated")}</div>}
    {error && <div className="notice error-notice" role="alert">{error}</div>}
    <AllAtOnce data={data} onDone={changed} />
    <ul className="data-source-list">{data.sources.map(s => <li key={s.key} data-state={s.install?.status ?? (s.active ? "ACTIVE" : "NONE")}>
      <div className="data-source-head">
        <div><strong>{s.key === "lab_population" ? t("dataSources.ownPopulation") : s.name}</strong> <span className={`badge ${s.need === "REQUIRED" ? "warning" : "neutral"}`}>{t(`dataSources.need.${s.need}` as never)}</span>{s.licensed && <> <span className="badge neutral">{t("dataSources.licence")}</span></>}
          <p className="muted">{t(`dataSources.use.${s.key}` as never)}</p></div>
        <div className="data-source-state">{s.active
          ? <><span className="badge success">{t("dataSources.inUse")}</span><small dir="ltr">{s.active.version}</small></>
          : s.stopped ? <><span className={`badge ${s.need === "OPTIONAL" ? "neutral" : "danger"}`}>{t("dataSources.stopped")}</span><small dir="ltr">{s.stopped}</small></>
          : <span className={`badge ${s.need === "REQUIRED" ? "danger" : "neutral"}`}>{t("dataSources.notInstalled")}</span>}
          {data.may_install && !(s.install && [...RUNNING, "AWAITING_APPROVAL"].includes(s.install.status)) && open !== s.key &&
            <button type="button" className={s.active ? "secondary small" : "primary small"} onClick={() => setOpen(s.key)}>{t(s.active ? "dataSources.newRelease" : "dataSources.install")}</button>}
          {data.may_approve && s.active && s.need !== "REQUIRED" && !s.install && open !== s.key && <button type="button" className="secondary small" onClick={() => void stopUsing(s)}>{t("dataSources.stopUsing")}</button>}</div>
      </div>
      {s.active?.predictors?.length ? <p className="muted">{t("dataSources.scoresRead")} {s.active.predictors.join(", ")}</p> : null}
      {offers?.[s.key]?.newer && !(s.install && [...RUNNING, "AWAITING_APPROVAL"].includes(s.install.status)) && <p><span className="badge warning">{t("dataSources.newerOffered")} {offers[s.key].release}</span></p>}
      {offers?.[s.key] && !offers[s.key].newer && offers[s.key].release && !offers[s.key].note && <p className="muted">{t("dataSources.newestInUse")} <bdi>{offers[s.key].release}</bdi></p>}
      {offers?.[s.key]?.note && <p className="muted">{offers[s.key].release ? `${t("dataSources.newestIs")} ${offers[s.key].release}. ` : ""}{t(`dataSources.note.${offers[s.key].note}` as never)}{offers[s.key].note === "RULES_PAGE" && <> <a href="/app/specifications">{t("nav.specifications")}</a></>}</p>}
      {offers?.[s.key]?.error && <p className="muted">{t("dataSources.publisherNotReached")}</p>}
      {s.install && <InstallState source={s} install={s.install} mayApprove={data.may_approve} onDone={approved => { if (approved) setOffers(o => o?.[s.key] ? { ...o, [s.key]: { ...o[s.key], newer: false } } : o); changed(); }} />}
      {open === s.key && <InstallForm source={s} offer={offers?.[s.key]} predictors={data.predictors} onCancel={() => setOpen(null)} onDone={changed} />}
    </li>)}</ul>
    <PredictionScores data={data} onDone={changed} />
    <ReplacedVersions />
  </section>;
}

/** A new laboratory installs seven or more sources: one click for all files that need no further answer, one approval for all clean checks. */
function AllAtOnce({ data, onDone }: { data: Overview; onDone: () => void }) {
  const { t, say } = useLanguage();
  const [busy, setBusy] = useState(false);
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<string[]>([]);
  const ready = data.sources.filter(s => !s.active && !s.licensed && (!s.install || s.install.status === "FAILED")).flatMap(s => {
    const file = s.files.find(f => !f.problem && (f.release || f.path === "own-rules" && (f.rules ?? 0) > 0 || s.key === "clingen_rules"));
    return file && !(file.path === "own-rules" && !file.rules) ? [{ source: s, path: file.path }] : [];
  });
  // The large ones last: they keep the server busy for a long time, and the small ones would wait behind them.
  const LARGE = ["exomiser", "reference", "gnomad", "vep", "clinvar"];
  ready.sort((x, y) => LARGE.indexOf(x.source.key) - LARGE.indexOf(y.source.key));
  const waiting = data.sources.filter(s => s.install?.status === "AWAITING_APPROVAL");
  const question = (s: Source) => s.install!.checks.some(c => c.startsWith("Please look at:"));
  const clean = waiting.filter(s => !question(s)), open = waiting.filter(question);
  async function each<X>(items: X[], name: (x: X) => string, work: (x: X) => Promise<unknown>) {
    setBusy(true); const wrong: string[] = [];
    for (const item of items) try { await work(item); } catch (e) { wrong.push(`${name(item)}: ${(e as Error).message}`); }
    setErrors(wrong); setBusy(false); setReason(""); onDone();
  }
  const installAll = () => each(ready, x => x.source.name, x => apiJson("/data-sources/install", { method: "POST", body: JSON.stringify({ source: x.source.key, path: x.path, release: null, licence: null,
    predictors: x.source.key === "vep" ? data.predictors.filter(p => !p.licensed && !p.problem).map(p => p.name) : [], predictor_licences: {} }) }));
  const approveAll = () => each(clean, s => s.name, s => apiJson(`/data-sources/installs/${s.install!.install_id}/decision`, { method: "POST", body: JSON.stringify({ approve: true, reason }) }));
  if (!errors.length && !(data.may_install && ready.length > 1) && !(data.may_approve && clean.length > 1)) return null;
  return <div className="notice all-at-once">
    {data.may_install && ready.length > 1 && <div><p>{t("dataSources.installAllHelp")} {ready.map(x => x.source.name).join(", ")}.</p>
      <button type="button" className="primary" disabled={busy} onClick={() => void installAll()}>{t("dataSources.installAll")} ({ready.length})</button></div>}
    {data.may_approve && clean.length > 1 && <div><p>{t("dataSources.approveAllHelp")}</p>
      <ul>{clean.map(s => <li key={s.key}><strong>{s.name} {s.install!.version}</strong>: {s.install!.checks.map(c => say(c)).join(" ")}</li>)}</ul>
      {open.length > 0 && <p>{t("dataSources.lookAtFirst")} {open.map(s => s.name).join(", ")}.</p>}
      <label>{t("dataSources.reason")}<input value={reason} onChange={e => setReason(e.target.value)} placeholder={t("dataSources.reasonExample")} /></label>
      <button type="button" className="primary" disabled={busy || reason.trim().length < 10} onClick={() => void approveAll()}>{t("dataSources.approveAll")} ({clean.length})</button></div>}
    {errors.length > 0 && <ul role="alert" className="danger-text">{errors.map(e => <li key={e}>{say(e)}</li>)}</ul>}
  </div>;
}

/** Scores are read together with VEP. A laboratory adds or removes one here without choosing the VEP file again. */
function PredictionScores({ data, onDone }: { data: Overview; onDone: () => void }) {
  const { t } = useLanguage();
  const vep = data.sources.find(s => s.key === "vep");
  const used = data.predictors.filter(p => p.in_use).map(p => p.name);
  const [chosen, setChosen] = useState<string[] | null>(null);
  const [licences, setLicences] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const picked = chosen ?? used;
  const running = !!vep?.install && [...RUNNING, "AWAITING_APPROVAL"].includes(vep.install.status);
  const changed = picked.length !== used.length || picked.some(n => !used.includes(n));
  const lacking = data.predictors.some(p => p.licensed && picked.includes(p.name) && !(licences[p.name] ?? p.licence ?? "").trim());
  async function apply() {
    setBusy(true); setError(null);
    try { await apiJson("/data-sources/install", { method: "POST", body: JSON.stringify({ source: "vep", path: "installed", release: null, licence: null, predictors: picked, predictor_licences: licences }) }); setChosen(null); onDone(); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  return <section className="prediction-scores" aria-label={t("dataSources.scoresTitle")}><h3>{t("dataSources.scoresTitle")}</h3>
    <p className="muted">{t("dataSources.scoresHelp")}</p>
    <ul className="data-source-list">{data.predictors.map(p => { const possible = p.in_use || !p.problem || p.can_download; return <li key={p.name}><div className="data-source-head">
      <div><strong>{p.name}</strong>{p.licensed && <> <span className="badge neutral">{t("dataSources.licence")}</span></>}<p className="muted">{t(`dataSources.score.${p.name}` as never)}</p></div>
      <div className="data-source-state">{p.in_use ? <><span className="badge success">{t("dataSources.inUse")}</span><small dir="ltr">{p.version === "as supplied" ? t("dataSources.noVersion") : p.version}</small></> : <span className="badge neutral">{t("dataSources.notInstalled")}</span>}
        {data.may_install && vep?.active && !running && possible && <label className="checkbox-row"><input type="checkbox" checked={picked.includes(p.name)} onChange={e => setChosen(e.target.checked ? [...picked, p.name] : picked.filter(n => n !== p.name))} /><span>{t("dataSources.useScore")}</span></label>}</div></div>
      {!p.in_use && p.problem && <p className={p.problem === "NOT_FOUND" ? "muted" : "danger-text"}>{t(p.can_download ? "dataSources.scoreDownload" : `dataSources.problem.${p.problem}` as never)} {!p.can_download && <><code>{p.file_hint}</code> — <a href={p.download_url} target="_blank" rel="noreferrer">{t("dataSources.publisherPage")}</a></>}</p>}
      {p.licensed && picked.includes(p.name) && data.may_install && !running && <label>{t("dataSources.licenceReference")}<input value={licences[p.name] ?? p.licence ?? ""} onChange={e => setLicences(l => ({ ...l, [p.name]: e.target.value }))} placeholder={t("dataSources.licenceExample")} /></label>}
    </li>; })}</ul>
    {!vep?.active && <p className="muted">{t("dataSources.scoresNeedVep")}</p>}
    {running && <p className="notice" role="status">{t("dataSources.scoresRunning")}</p>}
    {error && <p className="notice error-notice" role="alert">{error}</p>}
    {changed && !running && <div className="notice"><p>{t("dataSources.scoresApplyHelp")}</p><div className="actions-row"><button type="button" className="primary" disabled={busy || lacking} onClick={() => void apply()}>{t("dataSources.scoresApply")}</button>
      <button type="button" className="secondary" onClick={() => setChosen(null)}>{t("dataSources.cancel")}</button></div></div>}
  </section>;
}

type Replaced = { resource_id: string; name: string; version: string; size_bytes: number; in_use: boolean };

/** Every installation is a full copy: replaced versions can be removed when the disk space is needed. */
function ReplacedVersions() {
  const { t } = useLanguage();
  const [items, setItems] = useState<Replaced[]>([]);
  const [may, setMay] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const load = useCallback(async () => {
    try { const body = await apiJson("/data-sources/replaced") as { items: Replaced[]; may_remove: boolean }; setItems(body.items); setMay(body.may_remove); } catch (e) { setMessage((e as Error).message); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  async function remove(id: string) {
    setBusy(true); setMessage(null);
    try { const done = await apiJson(`/data-sources/replaced/${id}/remove`, { method: "POST", body: JSON.stringify({ reason: reason.trim() }) }) as { freed_bytes: number }; setOpen(null); setReason(""); setMessage(`${t("dataSources.freed")} ${size(done.freed_bytes)}`); await load(); }
    catch (e) { setMessage((e as Error).message); }
    finally { setBusy(false); }
  }
  if (!items.length && !message) return null;
  return <details className="replaced-versions"><summary>{t("dataSources.replaced")} ({items.length} · {size(items.reduce((sum, i) => sum + i.size_bytes, 0)) ?? "0"})</summary>
    <p className="muted">{t("dataSources.replacedHelp")}</p>
    {message && <p className="notice" role="status">{message}</p>}
    <ul className="data-source-list">{items.map(i => <li key={i.resource_id}><div className="data-source-head"><div><strong>{i.name}</strong> <small>{i.version}</small> · {size(i.size_bytes)}{i.in_use && <p className="muted">{t("dataSources.replacedInUse")}</p>}</div>
      {may && !i.in_use && open !== i.resource_id && <button type="button" className="secondary small" onClick={() => { setOpen(i.resource_id); setReason(""); }}>{t("dataSources.removeFiles")}</button>}</div>
      {open === i.resource_id && <div className="data-source-form"><label>{t("dataSources.removeReason")}<input value={reason} onChange={e => setReason(e.target.value)} /></label>
        <div className="actions-row"><button type="button" className="primary" disabled={busy || reason.trim().length < 10} onClick={() => void remove(i.resource_id)}>{t("dataSources.removeConfirm")}</button> <button type="button" className="secondary" onClick={() => setOpen(null)}>{t("dataSources.cancel")}</button></div></div>}
    </li>)}</ul></details>;
}

function InstallState({ source, install, mayApprove, onDone }: { source: Source; install: Install; mayApprove: boolean; onDone: (approved: boolean) => void }) {
  const { t, say } = useLanguage();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const started = new Date(install.started_at).toLocaleTimeString(uiLocale(), { hour: "2-digit", minute: "2-digit" });
  if (RUNNING.includes(install.status)) return <div className="notice" role="status"><strong>{t(`dataSources.step.${install.step ?? install.status}` as never)}</strong>{install.percent != null && <> <bdi>{install.percent} %</bdi></>} {t("dataSources.startedAt")} {started}. {t("dataSources.mayLeave")}</div>;
  if (install.status === "FAILED") return <div className="notice error-notice" role="alert"><strong>{t("dataSources.failed")}</strong> {install.error ? say(install.error) : ""}</div>;
  if (install.status !== "AWAITING_APPROVAL") return null;
  async function decide(approve: boolean) {
    setBusy(true); setError(null);
    try { await apiJson(`/data-sources/installs/${install.install_id}/decision`, { method: "POST", body: JSON.stringify({ approve, reason }) }); onDone(approve); }
    catch (e) { setError((e as Error).message); setBusy(false); }
  }
  return <div className="notice data-source-approval">
    <strong>{t("dataSources.readyToApprove")} {install.version}</strong>
    <ul>{install.checks.map(c => <li key={c}>{say(c)}</li>)}</ul>
    {install.requested_by && <p className="muted">{t("dataSources.installedBy")} {install.requested_by}</p>}
    {source.active && <p>{t("dataSources.replaces")} {source.active.version}. {t("dataSources.replacesHelp")}</p>}
    {mayApprove ? <>
      <label>{t("dataSources.reason")}<input value={reason} onChange={e => setReason(e.target.value)} placeholder={t("dataSources.reasonExample")} /></label>
      <div className="actions-row">
        <button type="button" className="primary" disabled={busy || reason.trim().length < 10} onClick={() => void decide(true)}>{t("dataSources.approve")}</button>
        <button type="button" className="secondary" disabled={busy || reason.trim().length < 10} onClick={() => void decide(false)}>{t("dataSources.refuse")}</button>
      </div></> : <p>{t("dataSources.directorApproves")}</p>}
    {error && <p className="notice error-notice" role="alert">{error}</p>}
  </div>;
}

function InstallForm({ source: given, offer, predictors, onCancel, onDone }: { source: Source; offer?: Offer; predictors: Predictor[]; onCancel: () => void; onDone: () => void }) {
  const { t } = useLanguage();
  const online: SourceFile[] = offer?.release && offer.can_download ? [{ path: `internet:${offer.release}`, file: null, release: offer.release, size_bytes: null, problem: null }] : [];
  const source = { ...given, files: offer?.newer ? [...online, ...given.files] : [...given.files, ...online] };
  const usable = source.files.filter(f => !f.problem);
  const [path, setPath] = useState(usable[0]?.path ?? "");
  const [release, setRelease] = useState("");
  const [licence, setLicence] = useState("");
  const [chosen, setChosen] = useState<string[]>(predictors.filter(p => !p.licensed && !p.problem).map(p => p.name));
  const [licences, setLicences] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const file = source.files.find(f => f.path === path);
  const askRelease = !!file && !file.release && file.path !== "own-rules" && source.key !== "clingen_rules";
  const missing = !path || (askRelease && !release.trim()) || (source.licensed && !licence.trim())
    || (source.key === "vep" && chosen.some(n => predictors.find(p => p.name === n)?.licensed && !(licences[n] ?? "").trim()));
  const name = (f: SourceFile) => f.path.startsWith("internet:") ? `${t("dataSources.downloadNow")} ${f.release}` : f.path === "download" ? t("dataSources.fromInternet") : f.path === "own-rules" ? `${t("dataSources.ownRules")} (${f.rules ?? 0})` : `${f.file} — ${[f.release, size(f.size_bytes), source.files.some(o => o !== f && o.file === f.file && o.release === f.release) ? f.path.slice(0, f.path.lastIndexOf("/")) : null].filter(Boolean).join(" · ")}`;   // the same file in two folders: say which
  async function submit() {
    setBusy(true); setError(null);
    try {
      await apiJson("/data-sources/install", { method: "POST", body: JSON.stringify({ source: source.key, path, release: release.trim() || null, licence: licence.trim() || null,
        predictors: source.key === "vep" ? chosen : [], predictor_licences: source.key === "vep" ? licences : {} }) });
      onDone();
    } catch (e) { setError((e as Error).message); setBusy(false); }
  }
  return <div className="data-source-form">
    {source.files.length ? <fieldset><legend>{t("dataSources.chooseFile")}</legend>{source.files.map(f => <label key={f.path} className="checkbox-row">
      <input type="radio" name={`file-${source.key}`} checked={path === f.path} disabled={!!f.problem} onChange={() => setPath(f.path)} /><span>{name(f)}{f.problem && <small className="danger-text"> {t(`dataSources.problem.${f.problem}` as never)}</small>}</span></label>)}</fieldset>
      : <div className="notice"><p>{t("dataSources.noFile")}</p></div>}
    {source.file_hint && <p className="muted">{t(source.key === "lab_population" ? "dataSources.ownFile" : "dataSources.getFile")} <code>{source.file_hint}</code>{source.key !== "lab_population" && <> — <a href={source.download_url} target="_blank" rel="noreferrer">{source.publisher}</a></>}</p>}
    {askRelease && <label>{t("dataSources.release")}<input value={release} onChange={e => setRelease(e.target.value)} placeholder={source.key === "lab_population" ? "2026-12" : "4.1"} /></label>}
    {source.licensed && <label>{t("dataSources.licenceReference")}<input value={licence} onChange={e => setLicence(e.target.value)} placeholder={t("dataSources.licenceExample")} /></label>}
    {source.key === "vep" && <fieldset><legend>{t("dataSources.scores")}</legend>{predictors.some(p => p.problem !== "NOT_FOUND") ? predictors.filter(p => p.problem !== "NOT_FOUND").map(p => <div key={p.name}><label className="checkbox-row">
      <input type="checkbox" disabled={!!p.problem} checked={chosen.includes(p.name)} onChange={e => setChosen(c => e.target.checked ? [...c, p.name] : c.filter(n => n !== p.name))} />
      <span>{p.name}{p.problem && <small className="danger-text"> {t(`dataSources.problem.${p.problem}` as never)}</small>}</span></label>
      {p.licensed && chosen.includes(p.name) && <label>{t("dataSources.licenceReference")}<input value={licences[p.name] ?? ""} onChange={e => setLicences(l => ({ ...l, [p.name]: e.target.value }))} /></label>}</div>)
      : <p className="muted">{t("dataSources.noScores")}</p>}</fieldset>}
    {error && <p className="notice error-notice" role="alert">{error}</p>}
    <div className="actions-row"><button type="button" className="primary" disabled={busy || missing} onClick={() => void submit()}>{t("dataSources.install")}</button>
      <button type="button" className="secondary" onClick={onCancel}>{t("dataSources.cancel")}</button></div>
  </div>;
}
