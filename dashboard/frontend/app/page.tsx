"use client";

import React, { useEffect, useMemo, useState } from "react";
import { API_BASE, apiFetch } from "@/lib/api";

type Tab =
  | "studio"
  | "overview"
  | "research"
  | "training"
  | "production"
  | "multiplatform"
  | "library"
  | "scheduler"
  | "competitors"
  | "tracker"
  | "analytics"
  | "intelligence"
  | "history"
  | "settings";

interface ChannelAccount {
  id: number;
  slug: string;
  name: string;
  handle: string;
  description: string;
  identity_summary: string;
  training_source_type: string;
  strategy_profile: any;
  research_prefs: any;
  generation_settings: any;
  ig_account_id: number | null;
  stats: {
    topics_today: number;
    approved_today: number;
    videos_generated: number;
    historical_posts: number;
    reference_docs: number;
    run_status: string;
    run_progress: number;
    run_detail: string;
    run_error: string;
  };
}

interface Topic {
  id: number;
  account_id?: number;
  date: string;
  rank: number;
  title: string;
  summary: string;
  artists: string[];
  category?: string;
  source_links: string[];
  why_trending: string;
  reason_recommended?: string;
  reference_match?: string[];
  dedup_status?: string;
  relevance_score: number;
  viral_score?: number;
  trending_potential: string;
  suggested_format: string;
  source_video_url: string;
  status: string;
}

interface VideoJob {
  id: number;
  date: string;
  post_number: number;
  slug: string;
  title: string;
  format: string;
  status: string;
  stage_detail: string;
  progress_pct: number;
  output_file: string;
  thumbnail_file: string;
  duration_sec: number;
  caption: string;
  hashtags: string;
  source_credit: string;
  approved: number;
  error_message: string;
}

interface IgAccount {
  id: number;
  ig_user_id: string;
  username: string;
  is_default: number;
}

interface ScheduledPost {
  id: number;
  job_id: number;
  ig_account_id: number;
  ig_username: string;
  video_title: string;
  post_number: number;
  video_date: string;
  output_file: string;
  scheduled_at: string;
  container_id: string;
  ig_media_id: string;
  ig_permalink: string;
  status: string;
  published_at: string;
  error_message: string;
}

const NAV: { id: Tab; label: string }[] = [
  { id: "studio", label: "4-Account Studio" },
  { id: "overview", label: "Overview" },
  { id: "research", label: "Topic Research (5)" },
  { id: "production", label: "Video Production" },
  { id: "multiplatform", label: "Multi-Platform Studio" },
  { id: "library", label: "Content Library" },
  { id: "scheduler", label: "Instagram Scheduler" },
  { id: "competitors", label: "IG Reference Pages" },
  { id: "tracker", label: "Reels Tracker" },
  { id: "analytics", label: "Performance Insights" },
  { id: "intelligence", label: "Research Intelligence" },
  { id: "history", label: "Publishing History" },
  { id: "training", label: "Strategy & Training" },
  { id: "settings", label: "Settings & Integrations" },
];

export default function HiffiDashboard() {
  const [tab, setTab] = useState<Tab>("studio");
  const [targetDate, setTargetDate] = useState<string>("");
  const [channelAccounts, setChannelAccounts] = useState<ChannelAccount[]>([]);
  const [activeAccountId, setActiveAccountId] = useState<number>(1);
  const [overview, setOverview] = useState<any>({});
  const [topics, setTopics] = useState<Topic[]>([]);
  const [jobs, setJobs] = useState<VideoJob[]>([]);
  const [accounts, setAccounts] = useState<IgAccount[]>([]);
  const [posts, setPosts] = useState<ScheduledPost[]>([]);
  const [historyEntries, setHistoryEntries] = useState<any[]>([]);
  const [settings, setSettings] = useState<any>(null);
  const [busy, setBusy] = useState<string>("");
  const [banner, setBanner] = useState<{ type: "ok" | "err"; msg: string } | null>(null);

  // Training & Multi-Account states
  const [histPosts, setHistPosts] = useState<{ total: number; items: any[] }>({ total: 0, items: [] });
  const [refDocs, setRefDocs] = useState<any[]>([]);
  const [reviewQueue, setReviewQueue] = useState<{ total: number; items: any[] }>({ total: 0, items: [] });
  const [importsList, setImportsList] = useState<any[]>([]);
  const [globalAllocations, setGlobalAllocations] = useState<any[]>([]);
  const [xlsxFile, setXlsxFile] = useState<File | null>(null);
  const [docFile, setDocFile] = useState<File | null>(null);
  const [prefsFocus, setPrefsFocus] = useState("");
  const [prefsTone, setPrefsTone] = useState("");

  // Scheduling & Integration inputs
  const [igToken, setIgToken] = useState("");
  const [scheduleJobId, setScheduleJobId] = useState<number | null>(null);
  const [scheduleAt, setScheduleAt] = useState<string>("");
  const [scheduleAccountId, setScheduleAccountId] = useState<number>(0);

  // Intelligence & Reels Tracker states
  const [competitors, setCompetitors] = useState<any[]>([]);
  const [trackerData, setTrackerData] = useState<{ total: number; uploaded_count: number; scheduled_count: number; generated_count: number; entries: any[] }>({
    total: 0, uploaded_count: 0, scheduled_count: 0, generated_count: 0, entries: [],
  });
  const [trackerForm, setTrackerForm] = useState({
    date: "", platform: "instagram", title: "", caption: "", original_link: "", uploaded_link: "", status: "uploaded",
  });
  const [hiffiInsights, setHiffiInsights] = useState<any>({ reels: [], top_artists: [], avg_views: 0, avg_engagement_rate: 0 });
  const [intelSummary, setIntelSummary] = useState<any>({ trending_artists: [], top_hooks: [] });
  const [compUrl, setCompUrl] = useState("");
  const [compCat, setCompCat] = useState("Hip-Hop Media");
  const [mpItems, setMpItems] = useState<any[]>([]);
  const [selectedPlatforms, setSelectedPlatforms] = useState<string[]>(["instagram", "facebook", "tiktok", "x", "youtube_shorts", "carousel"]);

  const activeAccount = useMemo(
    () => channelAccounts.find((a) => a.id === activeAccountId) || channelAccounts[0] || null,
    [channelAccounts, activeAccountId]
  );

  const selectedIds = useMemo(
    () => topics.filter((t) => t.status === "selected" || t.status === "approved").map((t) => t.id),
    [topics]
  );

  async function refreshAll(d = targetDate, accId = activeAccountId) {
    try {
      const [ch, ov, tp, jb, ac, ps, hs, st, cp, trk, hi, isum, mp, hposts, rdocs, rq, imp, alloc] = await Promise.all([
        apiFetch<{ accounts: ChannelAccount[] }>(`/api/accounts?when=${d}`),
        apiFetch(`/api/accounts/${accId}/overview?when=${d}`),
        apiFetch<{ topics: Topic[] }>(`/api/research/topics?when=${d}&account_id=${accId}`),
        apiFetch<{ jobs: VideoJob[] }>(`/api/production/jobs?when=${d}&account_id=${accId}`),
        apiFetch<{ accounts: IgAccount[] }>(`/api/instagram/accounts`),
        apiFetch<{ posts: ScheduledPost[] }>(`/api/instagram/posts?account_id=${accId}`),
        apiFetch<{ entries: any[] }>(`/api/history`),
        apiFetch(`/api/settings`),
        apiFetch<{ pages: any[] }>(`/api/intelligence/competitors?account_id=${accId}`),
        apiFetch<any>(`/api/reels-tracker?account_id=${accId}`),
        apiFetch(`/api/intelligence/hiffi-insights?account_id=${accId}`),
        apiFetch(`/api/intelligence/summary?account_id=${accId}`),
        apiFetch<{ items: any[] }>(`/api/multiplatform/variants?when=${d}&account_id=${accId}`),
        apiFetch<{ total: number; items: any[] }>(`/api/accounts/${accId}/history-posts?limit=40`),
        apiFetch<{ docs: any[] }>(`/api/accounts/${accId}/reference-docs`),
        apiFetch<{ total: number; items: any[] }>(`/api/training/review-queue?limit=40`),
        apiFetch<{ imports: any[] }>(`/api/training/imports`),
        apiFetch<{ allocations: any[] }>(`/api/research/allocations?when=${d}`),
      ]);
      setChannelAccounts(ch.accounts || []);
      const currAcc = (ch.accounts || []).find((a) => a.id === accId);
      if (currAcc) {
        setPrefsFocus(currAcc.research_prefs?.focus || "");
        setPrefsTone(currAcc.generation_settings?.tone || "");
      }
      setOverview(ov);
      setTopics(tp.topics || []);
      setJobs(jb.jobs || []);
      setAccounts(ac.accounts || []);
      if (ac.accounts?.length && !scheduleAccountId) setScheduleAccountId(ac.accounts[0].id);
      setPosts(ps.posts || []);
      setHistoryEntries(hs.entries || []);
      setSettings(st);
      setCompetitors(cp.pages || []);
      setTrackerData(trk || { total: 0, uploaded_count: 0, scheduled_count: 0, generated_count: 0, entries: [] });
      setHiffiInsights(hi);
      setIntelSummary(isum);
      setMpItems(mp.items || []);
      setHistPosts(hposts);
      setRefDocs(rdocs.docs || []);
      setReviewQueue(rq);
      setImportsList(imp.imports || []);
      setGlobalAllocations(alloc.allocations || []);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    }
  }

  async function addCompetitor() {
    if (!compUrl.trim()) return;
    setBusy("Adding reference page...");
    try {
      await apiFetch("/api/intelligence/competitors", {
        method: "POST",
        body: JSON.stringify({ profile_url: compUrl.trim(), category: compCat, account_id: activeAccountId }),
      });
      setCompUrl("");
      setBanner({ type: "ok", msg: "Reference Instagram page added to account!" });
      refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function removeCompetitor(id: number) {
    await apiFetch(`/api/intelligence/competitors/${id}`, { method: "DELETE" });
    refreshAll(targetDate, activeAccountId);
  }

  async function addTrackerEntry() {
    if (!trackerForm.title.trim()) {
      setBanner({ type: "err", msg: "Enter a reel title/topic before adding." });
      return;
    }
    setBusy("Adding reel entry...");
    try {
      await apiFetch("/api/reels-tracker", {
        method: "POST",
        body: JSON.stringify({
          ...trackerForm,
          account_id: activeAccountId,
          date: trackerForm.date || targetDate,
        }),
      });
      setTrackerForm({ date: "", platform: "instagram", title: "", caption: "", original_link: "", uploaded_link: "", status: "uploaded" });
      setBanner({ type: "ok", msg: "Reel added to tracker!" });
      await refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function updateTrackerEntry(entryId: number, patch: any) {
    await apiFetch(`/api/reels-tracker/${entryId}`, { method: "PATCH", body: JSON.stringify(patch) });
    await refreshAll(targetDate, activeAccountId);
  }

  async function deleteTrackerEntry(entryId: number) {
    await apiFetch(`/api/reels-tracker/${entryId}`, { method: "DELETE" });
    setBanner({ type: "ok", msg: "Entry removed from Reels Tracker." });
    await refreshAll(targetDate, activeAccountId);
  }

  async function deleteVariant(variantId: number) {
    await apiFetch(`/api/multiplatform/variants/${variantId}`, { method: "DELETE" });
    setBanner({ type: "ok", msg: "Variant removed." });
    await refreshAll(targetDate, activeAccountId);
  }

  async function syncHiffiInsights() {
    setBusy("Syncing account Instagram Insights...");
    try {
      await apiFetch(`/api/intelligence/sync-hiffi-insights?account_id=${activeAccountId}`, { method: "POST" });
      setBanner({ type: "ok", msg: "Account Reels insights synced!" });
      refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function generateMultiPlatform(topicId: number, autoBest = false) {
    setBusy(autoBest ? "Analyzing topic & picking best format..." : `Queueing all ${selectedPlatforms.length} video/content types in Multi-Platform Studio...`);
    try {
      await apiFetch("/api/multiplatform/generate", {
        method: "POST",
        body: JSON.stringify({ topic_id: topicId, platforms: selectedPlatforms, auto_best: autoBest }),
      });
      setBanner({
        type: "ok",
        msg: autoBest
          ? "Analyzed topic & queued best winning version!"
          : `Queued all ${selectedPlatforms.length} platform formats in Multi-Platform Studio!`,
      });
      setTab("multiplatform");
      refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function addExtraVariant(centralId: number, platform: string) {
    setBusy(`Adding ${platform.replace("_", " ")} version...`);
    try {
      await apiFetch(`/api/multiplatform/central/${centralId}/add-variant`, {
        method: "POST",
        body: JSON.stringify({ platform }),
      });
      setBanner({ type: "ok", msg: `Queued ${platform.replace("_", " ")} version.` });
      refreshAll(targetDate);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function patchVariant(variantId: number, patch: any) {
    const updated = await apiFetch<any>(`/api/multiplatform/variants/${variantId}`, { method: "PATCH", body: JSON.stringify(patch) });
    if (patch.approved === true) {
      if (updated?.video_job_id) {
        setBanner({ type: "ok", msg: "Approved & moved to Content Library — ready to schedule on Instagram!" });
      } else {
        setBanner({ type: "err", msg: "Variant marked approved, but wait for render to complete before moving to Content Library." });
      }
    }
    await refreshAll(targetDate, activeAccountId);
  }

  async function approveAllCentral(centralId: number) {
    setBusy("Approving all completed versions & moving to Content Library...");
    try {
      await apiFetch(`/api/multiplatform/central/${centralId}/approve-all`, { method: "POST" });
      setBanner({ type: "ok", msg: "All completed versions approved & moved to Content Library!" });
      setTab("library");
      await refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function regenerateVariant(variantId: number) {
    await apiFetch(`/api/multiplatform/variants/${variantId}/regenerate`, { method: "POST" });
    setBanner({ type: "ok", msg: "Variant re-queued." });
    refreshAll(targetDate);
  }

  useEffect(() => {
    const today = new Date().toISOString().slice(0, 10);
    setTargetDate(today);
    setScheduleAt(new Date(Date.now() + 3600_000).toISOString().slice(0, 16));
  }, []);

  useEffect(() => {
    if (targetDate) refreshAll(targetDate, activeAccountId);
  }, [targetDate, activeAccountId]);

  // Live SSE updates for Video Production (scoped to activeAccountId)
  useEffect(() => {
    if (!targetDate) return;
    const es = new EventSource(`${API_BASE}/api/production/events?when=${targetDate}&account_id=${activeAccountId}`);
    es.addEventListener("jobs", (ev) => {
      try {
        setJobs(JSON.parse((ev as MessageEvent).data));
      } catch {}
    });
    return () => es.close();
  }, [targetDate, activeAccountId]);

  // Live polling for Multi-Platform Studio while any variant is queued/rendering
  useEffect(() => {
    if (!targetDate) return;
    const hasActive = mpItems.some((c) => (c.variants || []).some((v: any) => v.status === "queued" || v.status === "rendering"));
    if (!hasActive) return;
    const timer = setInterval(async () => {
      try {
        const res = await apiFetch<{ items: any[] }>(`/api/multiplatform/variants?when=${targetDate}&account_id=${activeAccountId}`);
        setMpItems(res.items || []);
      } catch {}
    }, 3000);
    return () => clearInterval(timer);
  }, [targetDate, activeAccountId, mpItems]);

  async function handleGenerateTopics(force = false, accId = activeAccountId) {
    const accName = channelAccounts.find((a) => a.id === accId)?.name || "Account";
    setBusy(`Generating 5 unique topics for ${accName}...`);
    setBanner(null);
    try {
      const res = await apiFetch<{ topics: Topic[] }>(`/api/accounts/${accId}/topics/generate?when=${targetDate}&force_refresh=${force}`, { method: "POST" });
      if (accId === activeAccountId) setTopics(res.topics);
      setBanner({ type: "ok", msg: `Generated ${res.topics.length} unique topics for ${accName}.` });
      await refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function handleRegenerateAccountAll(accId = activeAccountId) {
    const accName = channelAccounts.find((a) => a.id === accId)?.name || "Account";
    setBusy(`Regenerating all unapproved topics for ${accName} (with global dedup)...`);
    try {
      await apiFetch(`/api/accounts/${accId}/topics/regenerate-all?when=${targetDate}`, { method: "POST" });
      setBanner({ type: "ok", msg: `Regenerated topics for ${accName} with global duplicate checks.` });
      await refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function handleGenerateAllAccounts(force = false) {
    setBusy("Generating 4 × 5 = 20 unique topics across all 4 accounts (with global duplicate prevention)...");
    setBanner(null);
    try {
      const res = await apiFetch<{ total_topics: number }>(`/api/research/generate-all?when=${targetDate}&force_refresh=${force}`, { method: "POST" });
      setBanner({ type: "ok", msg: `Generated ${res.total_topics} unique topics across all 4 accounts for ${targetDate}.` });
      await refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function toggleTopic(topic: Topic, targetStatus?: string) {
    const isSel = topic.status === "selected" || topic.status === "approved";
    const next = targetStatus || (isSel ? "candidate" : "approved");
    const res = await apiFetch<{ topics: Topic[] }>(`/api/research/topics/${topic.id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: next }),
    });
    setTopics(res.topics);
    refreshAll(targetDate, activeAccountId);
  }

  async function regenerateSingleTopic(id: number) {
    setBusy("Regenerating topic with global duplicate check...");
    try {
      await apiFetch(`/api/research/topics/${id}/regenerate`, { method: "POST" });
      setBanner({ type: "ok", msg: "Topic regenerated cleanly (globally unique)." });
      await refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function importXlsx(useDefault = false) {
    setBusy("Importing Hiffi Work progress .xlsx & building 3 account profiles...");
    try {
      const fd = new FormData();
      if (!useDefault && xlsxFile) fd.append("file", xlsxFile);
      const res = await fetch(`${API_BASE}/api/training/import-xlsx`, { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "XLSX import failed");
      setXlsxFile(null);
      setBanner({
        type: "ok",
        msg: `Spreadsheet imported: ${data.import.imported_rows} new assigned, ${data.import.skipped_duplicates} duplicates skipped, ${data.import.flagged_rows} flagged for review.`,
      });
      await refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function importReferenceDoc(useDefault = false) {
    setBusy("Importing reference strategy document...");
    try {
      const fd = new FormData();
      fd.append("account_id", String(activeAccountId));
      if (!useDefault && docFile) fd.append("file", docFile);
      const res = await fetch(`${API_BASE}/api/training/import-doc`, { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Document import failed");
      setDocFile(null);
      setBanner({ type: "ok", msg: `Imported ${data.result.filename} (${data.result.chars.toLocaleString()} chars extracted).` });
      await refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function resolveReviewItem(recordId: number, action: "assign" | "ignore", assignAccId?: number) {
    try {
      await apiFetch(`/api/training/review-queue/${recordId}`, {
        method: "POST",
        body: JSON.stringify({ action, account_id: assignAccId }),
      });
      setBanner({ type: "ok", msg: action === "assign" ? "Record assigned & profile updated." : "Record dismissed." });
      await refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    }
  }

  async function saveAccountPreferences() {
    setBusy("Saving account preferences...");
    try {
      await apiFetch(`/api/accounts/${activeAccountId}`, {
        method: "PATCH",
        body: JSON.stringify({
          research_prefs: { focus: prefsFocus },
          generation_settings: { tone: prefsTone },
        }),
      });
      setBanner({ type: "ok", msg: "Account research & generation settings saved." });
      await refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function generateSingleTopic(topicId: number) {
    return generateMultiPlatform(topicId, false);
  }

  async function replaceTopic(id: number) {
    setBusy("Replacing topic with global dedup...");
    try {
      await apiFetch(`/api/research/topics/${id}/replace`, { method: "POST" });
      await refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function approveAndGenerate() {
    if (selectedIds.length === 0) {
      setBanner({ type: "err", msg: "Please approve/select at least 1 topic to generate." });
      return;
    }
    setBusy(`Sending ${selectedIds.length} approved topic(s) for ${activeAccount?.name || "Account"} to Multi-Platform Studio (all formats)...`);
    try {
      await apiFetch("/api/multiplatform/generate-approved", {
        method: "POST",
        body: JSON.stringify({
          date: targetDate,
          account_id: activeAccountId,
          topic_ids: selectedIds,
          platforms: selectedPlatforms,
          auto_best: false,
        }),
      });
      setBanner({
        type: "ok",
        msg: `${selectedIds.length} topic(s) queued in Multi-Platform Studio across ${selectedPlatforms.length} platform formats!`,
      });
      setTab("multiplatform");
      refreshAll(targetDate, activeAccountId);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function updateJob(jobId: number, patch: { title?: string; caption?: string; hashtags?: string; approved?: boolean }) {
    const updated = await apiFetch<VideoJob>(`/api/production/jobs/${jobId}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    });
    setJobs((prev) => prev.map((j) => (j.id === jobId ? updated : j)));
  }

  async function approveAllVideos() {
    await apiFetch(`/api/production/approve-all?when=${targetDate}&account_id=${activeAccountId}`, { method: "POST" });
    setBanner({ type: "ok", msg: `All completed videos approved for ${activeAccount?.name || "Account"}.` });
    refreshAll(targetDate, activeAccountId);
  }

  async function retryJob(jobId: number) {
    await apiFetch(`/api/production/jobs/${jobId}/retry`, { method: "POST" });
    setBanner({ type: "ok", msg: "Job re-queued." });
  }

  async function dismissJob(jobId: number) {
    await apiFetch(`/api/production/jobs/${jobId}`, { method: "DELETE" });
    refreshAll(targetDate);
  }

  async function connectInstagram() {
    if (!igToken.trim()) return;
    setBusy("Connecting Instagram Professional account...");
    try {
      await apiFetch("/api/instagram/connect", { method: "POST", body: JSON.stringify({ access_token: igToken.trim() }) });
      setIgToken("");
      setBanner({ type: "ok", msg: "Instagram Professional account connected!" });
      refreshAll(targetDate);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    } finally {
      setBusy("");
    }
  }

  async function schedulePost() {
    if (!scheduleJobId || !scheduleAccountId) {
      setBanner({ type: "err", msg: "Select an approved video and a connected Instagram account." });
      return;
    }
    try {
      await apiFetch("/api/instagram/schedule", {
        method: "POST",
        body: JSON.stringify({
          job_id: scheduleJobId,
          ig_account_id: scheduleAccountId,
          scheduled_at: new Date(scheduleAt).toISOString(),
        }),
      });
      setScheduleJobId(null);
      setBanner({ type: "ok", msg: "Post scheduled on Instagram!" });
      refreshAll(targetDate);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message });
    }
  }

  return (
    <div className="min-h-screen bg-[#0A0A0A] text-white flex">
      {/* Sidebar */}
      <aside className="w-64 border-r border-zinc-800 p-5 flex flex-col gap-6 shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-lg bg-[#E12033] flex items-center justify-center font-black text-xl">H</div>
          <div>
            <div className="font-black tracking-wider text-lg">HIFFI</div>
            <div className="text-xs text-zinc-400">Content Studio</div>
          </div>
        </div>

        <div>
          <label className="text-xs text-zinc-400 block mb-1">Active Channel Account</label>
          <select
            value={activeAccountId}
            onChange={(e) => setActiveAccountId(Number(e.target.value))}
            className="w-full bg-zinc-900 border border-zinc-700 rounded px-2.5 py-1.5 text-sm font-semibold text-white"
          >
            {channelAccounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name} ({a.stats.topics_today}/5)
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="text-xs text-zinc-400 block mb-1">Production Date</label>
          <input
            type="date"
            value={targetDate}
            onChange={(e) => setTargetDate(e.target.value)}
            className="w-full bg-zinc-900 border border-zinc-700 rounded px-2.5 py-1.5 text-sm"
          />
        </div>

        <nav className="flex flex-col gap-1">
          {NAV.map((n) => (
            <button
              key={n.id}
              onClick={() => setTab(n.id)}
              className={`text-left px-3 py-2 rounded-lg text-sm font-medium transition ${
                tab === n.id ? "bg-[#E12033] text-white" : "text-zinc-300 hover:bg-zinc-900"
              }`}
            >
              {n.label}
            </button>
          ))}
        </nav>

        {overview.sheet_url && (
          <a
            href={overview.sheet_url}
            target="_blank"
            rel="noreferrer"
            className="mt-auto text-center bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-semibold py-2 px-3 rounded-lg"
          >
            Open Google Sheet ↗
          </a>
        )}
      </aside>

      {/* Main Content */}
      <main className="flex-1 p-8 overflow-y-auto">
        {banner && (
          <div
            className={`mb-5 px-4 py-3 rounded-lg text-sm flex justify-between items-center ${
              banner.type === "ok" ? "bg-emerald-950 border border-emerald-700 text-emerald-200" : "bg-red-950 border border-red-700 text-red-200"
            }`}
          >
            <span>{banner.msg}</span>
            <button onClick={() => setBanner(null)} className="text-xs opacity-70 hover:opacity-100">✕</button>
          </div>
        )}
        {busy && <div className="mb-5 px-4 py-2 bg-zinc-900 border border-zinc-700 rounded-lg text-sm text-[#FFE14D]">{busy}</div>}

        {/* 0. 4-ACCOUNT STUDIO */}
        {tab === "studio" && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h1 className="text-2xl font-bold">Multi-Account Content Studio — {targetDate}</h1>
                <p className="text-sm text-zinc-400">
                  4 independent hip-hop channels · 5 unique topics per account (20 total) · global semantic duplicate protection
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={() => handleGenerateAllAccounts(false)}
                  className="bg-[#E12033] hover:bg-red-600 px-4 py-2 rounded-lg text-sm font-bold"
                >
                  Generate All 4 Accounts (20 Topics)
                </button>
                <button
                  onClick={() => handleGenerateAllAccounts(true)}
                  className="bg-zinc-800 hover:bg-zinc-700 px-3 py-2 rounded-lg text-sm"
                >
                  Refresh Live Feeds + Generate All
                </button>
              </div>
            </div>

            <div className="grid md:grid-cols-2 gap-5">
              {channelAccounts.map((acc) => {
                const isActive = acc.id === activeAccountId;
                const prof = acc.strategy_profile || {};
                const topArtists =
                  acc.slug === "atlanta_hiphop"
                    ? (prof.artists_and_personalities || []).slice(0, 5)
                    : (prof.top_artists || []).slice(0, 5).map((x: any) => x.name);
                return (
                  <div
                    key={acc.id}
                    className={`rounded-2xl border p-5 space-y-4 transition ${
                      isActive ? "bg-red-950/20 border-[#E12033]" : "bg-zinc-900 border-zinc-800"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <h2 className="text-lg font-bold">{acc.name}</h2>
                          {isActive && (
                            <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded bg-[#E12033] text-white">Active</span>
                          )}
                        </div>
                        <div className="text-xs text-zinc-400">{acc.handle}</div>
                      </div>
                      <span className="text-[11px] font-semibold px-2.5 py-1 rounded bg-zinc-800 text-zinc-300">
                        {acc.training_source_type === "document" ? "Atlanta PDF Strategy" : "Shared XLSX Profile"}
                      </span>
                    </div>

                    <p className="text-xs text-zinc-300 leading-relaxed">{acc.identity_summary || acc.description}</p>

                    <div className="grid grid-cols-4 gap-2 text-center">
                      <div className="bg-zinc-950 border border-zinc-800 rounded-lg p-2">
                        <div className="text-[10px] text-zinc-400">Topics</div>
                        <div className="text-base font-bold text-[#FFE14D]">{acc.stats.topics_today}/5</div>
                      </div>
                      <div className="bg-zinc-950 border border-zinc-800 rounded-lg p-2">
                        <div className="text-[10px] text-zinc-400">Approved</div>
                        <div className="text-base font-bold text-emerald-400">{acc.stats.approved_today}</div>
                      </div>
                      <div className="bg-zinc-950 border border-zinc-800 rounded-lg p-2">
                        <div className="text-[10px] text-zinc-400">Videos</div>
                        <div className="text-base font-bold">{acc.stats.videos_generated}</div>
                      </div>
                      <div className="bg-zinc-950 border border-zinc-800 rounded-lg p-2">
                        <div className="text-[10px] text-zinc-400">{acc.training_source_type === "document" ? "Ref Docs" : "Hist Posts"}</div>
                        <div className="text-base font-bold">
                          {acc.training_source_type === "document" ? acc.stats.reference_docs : acc.stats.historical_posts}
                        </div>
                      </div>
                    </div>

                    {topArtists.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {topArtists.map((art: string) => (
                          <span key={art} className="text-[11px] px-2 py-0.5 rounded bg-zinc-800 text-zinc-300">{art}</span>
                        ))}
                      </div>
                    )}

                    {acc.stats.run_status !== "idle" && (
                      <div className="text-[11px] text-zinc-400">
                        Status: <span className="text-zinc-200">{acc.stats.run_detail || acc.stats.run_status}</span>
                        {acc.stats.run_error && <span className="text-red-400 ml-2">({acc.stats.run_error})</span>}
                      </div>
                    )}

                    <div className="flex flex-wrap gap-2 pt-1">
                      <button
                        onClick={() => {
                          setActiveAccountId(acc.id);
                          setTab("research");
                        }}
                        className="px-3.5 py-2 rounded-lg text-xs font-bold bg-[#E12033] hover:bg-red-600 text-white"
                      >
                        Open Workspace & 5 Topics
                      </button>
                      <button
                        onClick={() => handleGenerateTopics(false, acc.id)}
                        className="px-3 py-2 rounded-lg text-xs font-semibold bg-zinc-800 hover:bg-zinc-700"
                      >
                        Generate 5 Topics
                      </button>
                      <button
                        onClick={() => {
                          setActiveAccountId(acc.id);
                          setTab("training");
                        }}
                        className="px-3 py-2 rounded-lg text-xs bg-zinc-800 hover:bg-zinc-700 text-zinc-300"
                      >
                        Training & Profile
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>

            {globalAllocations.length > 0 && (
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="font-bold text-sm">Global Topic Allocation Ledger ({globalAllocations.length} unique stories locked for {targetDate})</h2>
                  <span className="text-xs text-emerald-400">0 cross-account duplicates</span>
                </div>
                <div className="grid md:grid-cols-2 gap-2 text-xs">
                  {globalAllocations.map((g) => (
                    <div key={g.id} className="bg-zinc-950 border border-zinc-800 rounded-lg px-3 py-2 flex justify-between gap-2">
                      <span className="truncate"><strong className="text-[#ff6b78]">{g.account_name}:</strong> {g.canonical_title}</span>
                      <span className="text-zinc-400 shrink-0">{g.status}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* 1. OVERVIEW */}
        {tab === "overview" && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h1 className="text-2xl font-bold">{activeAccount?.name || "Account"} Overview — {targetDate}</h1>
                <p className="text-xs text-zinc-400">{activeAccount?.identity_summary}</p>
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() => handleGenerateTopics(false)}
                  className="bg-[#E12033] hover:bg-red-600 px-4 py-2 rounded-lg text-sm font-semibold"
                >
                  Generate 5 Topics
                </button>
                <button
                  onClick={() => setTab("studio")}
                  className="bg-zinc-800 hover:bg-zinc-700 px-3 py-2 rounded-lg text-sm"
                >
                  Switch Account
                </button>
              </div>
            </div>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {[
                ["Today's Topics", `${overview.topics_total ?? 0} / 5`],
                ["Topics Approved", overview.topics_selected ?? 0],
                ["Generating Now", overview.jobs_generating ?? 0],
                ["Completed Videos", overview.jobs_completed ?? 0],
                ["Awaiting Approval", overview.jobs_awaiting_approval ?? 0],
                ["Scheduled IG Posts", overview.ig_scheduled ?? 0],
                ["Published IG Posts", overview.ig_published ?? 0],
                ["Historical Posts", overview.historical_posts_count ?? 0],
                ["Produced This Month", overview.month_total ?? 0],
              ].map(([label, val]) => (
                <div key={String(label)} className="bg-zinc-900 border border-zinc-800 rounded-xl p-4">
                  <div className="text-xs text-zinc-400">{label}</div>
                  <div className="text-2xl font-bold mt-1">{val}</div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* 2. TOPIC RESEARCH (5 PER ACCOUNT) */}
        {tab === "research" && (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h1 className="text-2xl font-bold">{activeAccount?.name || "Account"} Topics ({topics.length}/5)</h1>
                <p className="text-sm text-zinc-400">
                  Account-tailored recommendations protected by global duplicate detection ({selectedIds.length} approved/selected for production).
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={() => handleGenerateTopics(false)}
                  className="bg-zinc-800 hover:bg-zinc-700 px-3 py-2 rounded-lg text-sm"
                >
                  Generate 5 Topics
                </button>
                <button
                  onClick={() => handleRegenerateAccountAll()}
                  className="bg-zinc-800 hover:bg-zinc-700 px-3 py-2 rounded-lg text-sm"
                >
                  Regenerate All 5
                </button>
                <button
                  onClick={approveAndGenerate}
                  disabled={selectedIds.length === 0}
                  className="bg-[#E12033] disabled:opacity-40 hover:bg-red-600 px-4 py-2 rounded-lg text-sm font-bold"
                >
                  Generate All Types ({selectedIds.length} Selected) → Multi-Platform Studio
                </button>
              </div>
            </div>

            <div className="grid gap-3">
              {topics.map((t) => {
                const selected = t.status === "selected" || t.status === "approved";
                const rejected = t.status === "rejected";
                return (
                  <div
                    key={t.id}
                    className={`p-4 rounded-xl border transition ${
                      selected ? "bg-red-950/30 border-[#E12033]" : rejected ? "bg-zinc-950 border-zinc-800 opacity-50" : "bg-zinc-900 border-zinc-800"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="space-y-1.5">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-xs font-bold px-2 py-0.5 rounded bg-zinc-800">#{t.rank}</span>
                          {t.category && (
                            <span className="text-xs px-2 py-0.5 rounded bg-purple-950/60 border border-purple-800 text-purple-200">{t.category}</span>
                          )}
                          <span className="text-xs font-semibold px-2 py-0.5 rounded bg-[#E12033]/20 text-[#ff6b78]">{t.suggested_format}</span>
                          <span className="text-xs font-semibold px-2 py-0.5 rounded bg-amber-500/20 text-[#FFE14D]">
                            Account Fit: {t.relevance_score}/100 · Viral: {t.viral_score ?? t.relevance_score}/100 ({t.trending_potential})
                          </span>
                          <span className="text-[11px] px-2 py-0.5 rounded bg-emerald-950/60 border border-emerald-800 text-emerald-300">
                            Global Dedup: {t.dedup_status || "unique"}
                          </span>
                          {t.artists.map((a) => (
                            <span key={a} className="text-xs px-2 py-0.5 rounded bg-zinc-800 text-zinc-200">{a}</span>
                          ))}
                        </div>
                        <h3 className="font-bold text-base">{t.title}</h3>
                        <p className="text-sm text-zinc-300">{t.summary}</p>
                        <p className="text-xs text-zinc-400">
                          <strong>Why relevant to {activeAccount?.name}:</strong> {t.reason_recommended || t.why_trending}
                        </p>
                        {t.reference_match && t.reference_match.length > 0 && (
                          <div className="flex flex-wrap gap-1.5 pt-0.5">
                            {t.reference_match.map((rm, idx) => (
                              <span key={idx} className="text-[11px] px-2 py-0.5 rounded bg-zinc-800/80 text-zinc-300">Ref: {rm}</span>
                            ))}
                          </div>
                        )}
                        {t.source_links.length > 0 && (
                          <div className="flex gap-3 text-xs text-blue-400 pt-1">
                            {t.source_links.map((link, i) => (
                              <a key={i} href={link} target="_blank" rel="noreferrer" className="underline">Source {i + 1} ↗</a>
                            ))}
                          </div>
                        )}
                      </div>
                      <div className="flex flex-col gap-1.5 shrink-0">
                        <button
                          onClick={() => toggleTopic(t, selected ? "candidate" : "approved")}
                          className={`px-3 py-1.5 rounded-lg text-xs font-bold ${
                            selected ? "bg-emerald-700 text-white" : "bg-[#E12033] hover:bg-red-600 text-white"
                          }`}
                        >
                          {selected ? "Approved ✓" : "Approve"}
                        </button>
                        <button
                          onClick={() => toggleTopic(t, "rejected")}
                          className="px-3 py-1.5 rounded-lg text-xs bg-zinc-800 hover:bg-zinc-700 text-zinc-300"
                        >
                          Reject
                        </button>
                        <button
                          onClick={() => regenerateSingleTopic(t.id)}
                          className="px-3 py-1.5 rounded-lg text-xs bg-zinc-800 hover:bg-zinc-700 text-zinc-200"
                        >
                          Regenerate
                        </button>
                        <button
                          onClick={() => replaceTopic(t.id)}
                          className="px-3 py-1.5 rounded-lg text-xs bg-zinc-800 hover:bg-zinc-700 text-zinc-300"
                        >
                          Replace
                        </button>
                        <button
                          onClick={() => generateSingleTopic(t.id)}
                          className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-indigo-700 hover:bg-indigo-600 text-white"
                        >
                          Generate All Video Types
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* 2B. STRATEGY, TRAINING DATA & REVIEW QUEUE */}
        {tab === "training" && activeAccount && (
          <div className="space-y-6">
            <div>
              <h1 className="text-2xl font-bold">{activeAccount.name} — Strategy Profile & Training Data</h1>
              <p className="text-sm text-zinc-400">
                {activeAccount.training_source_type === "document"
                  ? "Trained strictly from Atlanta HipHop PDF reference document (isolated from the 3-channel spreadsheet)."
                  : "Trained strictly from this account's isolated records in Hiffi Work progress .xlsx."}
              </p>
            </div>

            <div className="grid md:grid-cols-2 gap-5">
              {/* Importer Card */}
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5 space-y-4">
                <h2 className="font-bold text-base">Import & Update Training Sources</h2>
                <div className="space-y-2 border-b border-zinc-800 pb-4">
                  <div className="text-xs font-semibold text-zinc-300">Shared 3-Channel Spreadsheet (Official_Hiphop, Raphop Official, Hiphop Snippets)</div>
                  <div className="flex flex-wrap items-center gap-2">
                    <input type="file" accept=".xlsx" onChange={(e) => setXlsxFile(e.target.files?.[0] || null)} className="text-xs text-zinc-400" />
                    <button onClick={() => importXlsx(false)} disabled={!xlsxFile} className="px-3 py-1.5 rounded bg-[#E12033] disabled:opacity-40 text-xs font-bold">
                      Upload XLSX
                    </button>
                    <button onClick={() => importXlsx(true)} className="px-3 py-1.5 rounded bg-zinc-800 hover:bg-zinc-700 text-xs font-semibold">
                      Re-Import Hiffi Progress XLSX
                    </button>
                  </div>
                </div>

                <div className="space-y-2">
                  <div className="text-xs font-semibold text-zinc-300">Reference Strategy Document (PDF/DOCX for {activeAccount.name})</div>
                  <div className="flex flex-wrap items-center gap-2">
                    <input type="file" accept=".pdf,.docx,.txt" onChange={(e) => setDocFile(e.target.files?.[0] || null)} className="text-xs text-zinc-400" />
                    <button onClick={() => importReferenceDoc(false)} disabled={!docFile} className="px-3 py-1.5 rounded bg-[#E12033] disabled:opacity-40 text-xs font-bold">
                      Upload Doc
                    </button>
                    {activeAccount.slug === "atlanta_hiphop" && (
                      <button onClick={() => importReferenceDoc(true)} className="px-3 py-1.5 rounded bg-zinc-800 hover:bg-zinc-700 text-xs font-semibold">
                        Re-Import Atlanta PDF
                      </button>
                    )}
                  </div>
                </div>

                {importsList.length > 0 && (
                  <div className="pt-2 space-y-1 text-xs">
                    <div className="text-zinc-400 font-semibold">Recent Imports</div>
                    {importsList.slice(0, 4).map((imp) => (
                      <div key={imp.id} className="bg-zinc-950 rounded px-2.5 py-1.5 flex justify-between">
                        <span className="truncate">{imp.filename}</span>
                        <span className="text-zinc-400 shrink-0">
                          +{imp.imported_rows} new · {imp.skipped_duplicates} dups · {imp.flagged_rows} review
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Account Preferences Card */}
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5 space-y-3">
                <h2 className="font-bold text-base">Account Research & Generation Preferences</h2>
                <div>
                  <label className="text-xs text-zinc-400 block mb-1">Research Focus</label>
                  <textarea rows={3} value={prefsFocus} onChange={(e) => setPrefsFocus(e.target.value)} className="w-full bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-xs" />
                </div>
                <div>
                  <label className="text-xs text-zinc-400 block mb-1">Storytelling & Voice Tone</label>
                  <input value={prefsTone} onChange={(e) => setPrefsTone(e.target.value)} className="w-full bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-xs" />
                </div>
                <button onClick={saveAccountPreferences} className="bg-[#E12033] hover:bg-red-600 px-4 py-2 rounded-lg text-xs font-bold">
                  Save Account Settings
                </button>
              </div>
            </div>

            {/* Learned Strategy Profile */}
            <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5 space-y-3">
              <h2 className="font-bold text-base">Learned Content Profile — {activeAccount.name}</h2>
              {activeAccount.training_source_type === "document" ? (
                <div className="grid md:grid-cols-2 gap-4 text-xs">
                  <div>
                    <div className="font-semibold text-zinc-300 mb-1">Preferred Topics (PDF)</div>
                    <ul className="list-disc pl-4 space-y-1 text-zinc-400">
                      {(activeAccount.strategy_profile?.preferred_topics || []).map((t: string, i: number) => <li key={i}>{t}</li>)}
                    </ul>
                  </div>
                  <div>
                    <div className="font-semibold text-zinc-300 mb-1">Artists & Personalities (PDF)</div>
                    <div className="flex flex-wrap gap-1.5">
                      {(activeAccount.strategy_profile?.artists_and_personalities || []).map((a: string) => (
                        <span key={a} className="px-2 py-0.5 rounded bg-zinc-800 text-zinc-200">{a}</span>
                      ))}
                    </div>
                    <div className="font-semibold text-zinc-300 mt-3 mb-1">Tone & Storytelling</div>
                    <p className="text-zinc-400">{activeAccount.strategy_profile?.tone_and_storytelling}</p>
                    <div className="font-semibold text-zinc-300 mt-3 mb-1">Reference Docs Stored ({refDocs.length})</div>
                    {refDocs.map((d) => (
                      <div key={d.id} className="text-zinc-400">{d.filename} ({d.created_at})</div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="space-y-4 text-xs">
                  <div className="flex flex-wrap gap-2">
                    {(activeAccount.strategy_profile?.top_artists || []).slice(0, 15).map((a: any) => (
                      <span key={a.name} className="px-2.5 py-1 rounded bg-zinc-800 text-zinc-200">{a.name} ({a.count})</span>
                    ))}
                  </div>
                  <div className="space-y-1.5">
                    <div className="font-semibold text-zinc-300">Historical Posts Imported for {activeAccount.name} ({histPosts.total})</div>
                    {histPosts.items.slice(0, 12).map((hp) => (
                      <div key={hp.id} className="bg-zinc-950 border border-zinc-800 rounded px-3 py-2 flex justify-between gap-3">
                        <span className="truncate">{hp.title || hp.purpose}</span>
                        <span className="text-zinc-400 shrink-0">{hp.sheet_name} · {hp.category}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Manual Review Queue */}
            <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="font-bold text-base">Flagged Spreadsheet Records Needing Manual Review ({reviewQueue.total})</h2>
                <span className="text-xs text-zinc-400">Records without unambiguous handles are held here instead of being misassigned</span>
              </div>
              <div className="space-y-2">
                {reviewQueue.items.slice(0, 15).map((item) => (
                  <div key={item.id} className="bg-zinc-950 border border-zinc-800 rounded-lg p-3 flex flex-wrap items-center justify-between gap-3 text-xs">
                    <div className="space-y-0.5 max-w-2xl">
                      <div className="font-semibold">{item.title || item.purpose || item.drive_url || `Row ${item.row_number}`}</div>
                      <div className="text-zinc-400">
                        Sheet: <strong>{item.sheet_name}</strong> (row {item.row_number}) · {item.assignment_reason}
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {channelAccounts
                        .filter((a) => a.slug !== "atlanta_hiphop")
                        .map((a) => (
                          <button
                            key={a.id}
                            onClick={() => resolveReviewItem(item.id, "assign", a.id)}
                            className="px-2.5 py-1 rounded bg-zinc-800 hover:bg-zinc-700 text-zinc-200"
                          >
                            Assign → {a.name}
                          </button>
                        ))}
                      <button
                        onClick={() => resolveReviewItem(item.id, "ignore")}
                        className="px-2.5 py-1 rounded bg-red-950/60 hover:bg-red-900 text-red-200"
                      >
                        Dismiss
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* 3. VIDEO PRODUCTION */}
        {tab === "production" && (
          <div className="space-y-5">
            <h1 className="text-2xl font-bold">Video Production Queue ({jobs.length} jobs)</h1>
            <div className="grid gap-3">
              {jobs.map((j) => (
                <div key={j.id} className="bg-zinc-900 border border-zinc-800 rounded-xl p-4 space-y-2">
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="text-xs font-bold px-2 py-0.5 rounded bg-zinc-800 mr-2">#{String(j.post_number).padStart(2, "0")}</span>
                      <span className="font-semibold">{j.title}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs uppercase px-2 py-0.5 rounded bg-zinc-800">{j.status}</span>
                      {j.status === "failed" && (
                        <>
                          <button onClick={() => retryJob(j.id)} className="text-xs bg-[#E12033] px-2.5 py-1 rounded">Retry</button>
                          <button onClick={() => dismissJob(j.id)} className="text-xs bg-zinc-800 hover:bg-zinc-700 px-2.5 py-1 rounded text-zinc-300">Dismiss</button>
                        </>
                      )}
                    </div>
                  </div>
                  <div className="w-full bg-zinc-800 h-2 rounded-full overflow-hidden">
                    <div className="bg-[#E12033] h-full transition-all" style={{ width: `${j.progress_pct}%` }} />
                  </div>
                  <div className="text-xs text-zinc-400 flex justify-between">
                    <span>{j.stage_detail}</span>
                    <span>{j.progress_pct}%</span>
                  </div>
                  {j.error_message && <div className="text-xs text-red-400 bg-red-950/40 p-2 rounded">{j.error_message}</div>}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* 3B. MULTI-PLATFORM STUDIO */}
        {tab === "multiplatform" && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h1 className="text-2xl font-bold">{activeAccount?.name || "Account"} — Multi-Platform Studio</h1>
                <p className="text-sm text-zinc-400">Generates all platform-native video formats (IG Reels, FB Reels, TikTok, X 1:1, YT Shorts & Carousel) per approved topic.</p>
              </div>
              <div className="flex flex-wrap gap-2">
                {["instagram", "facebook", "tiktok", "x", "youtube_shorts", "youtube_long", "carousel"].map((p) => {
                  const on = selectedPlatforms.includes(p);
                  return (
                    <button
                      key={p}
                      onClick={() => setSelectedPlatforms((prev) => (on ? prev.filter((x) => x !== p) : [...prev, p]))}
                      className={`px-2.5 py-1 rounded text-xs font-semibold ${on ? "bg-[#E12033] text-white" : "bg-zinc-800 text-zinc-400"}`}
                    >
                      {p.replace("_", " ").toUpperCase()}
                    </button>
                  );
                })}
              </div>
            </div>

            {mpItems.length === 0 && (
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-6 text-sm text-zinc-400">
                No adaptations yet for {activeAccount?.name || "this account"} on {targetDate}. Go to <strong>Topic Research (5)</strong>, approve topics, and click <strong>Generate All Types</strong>.
              </div>
            )}

            {mpItems.map((c) => {
              const existingPlats = new Set((c.variants || []).map((vi: any) => vi.platform));
              const addable = ["instagram", "facebook", "tiktok", "x", "youtube_shorts", "carousel"].filter((p) => !existingPlats.has(p));
              return (
              <div key={c.id} className="bg-zinc-900 border border-zinc-800 rounded-xl p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="font-bold text-lg">{c.title}</h2>
                    <div className="text-xs text-zinc-400">
                      <span className="text-[#ff6b78] font-semibold">{c.account_name || activeAccount?.name}</span> · Central Record #{c.id} · {c.variants?.length || 0} platform version(s)
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      onClick={() => approveAllCentral(c.id)}
                      className="px-3 py-1 rounded bg-emerald-700 hover:bg-emerald-600 text-xs font-bold text-white"
                    >
                      Approve All → Content Library
                    </button>
                    {addable.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                        <span className="text-zinc-500">Add format:</span>
                        {addable.map((ap) => (
                          <button
                            key={ap}
                            onClick={() => addExtraVariant(c.id, ap)}
                            className="px-2 py-0.5 rounded bg-zinc-800 hover:bg-zinc-700 text-zinc-300 uppercase font-semibold"
                          >
                            + {ap.replace("_", " ")}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
                <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {(c.variants || []).map((v: any) => (
                    <div key={v.id} className="bg-zinc-950 border border-zinc-800 rounded-xl p-4 space-y-2.5">
                      <div className="flex justify-between items-center gap-2">
                        <div className="flex items-center gap-1.5">
                          <span className="text-xs font-bold uppercase px-2 py-0.5 rounded bg-[#E12033]/20 text-[#ff6b78]">{v.platform.replace("_", " ")}</span>
                          {c.recommended_platforms?.includes(v.platform) && (
                            <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded bg-emerald-900/60 text-emerald-300">Best Pick</span>
                          )}
                        </div>
                        <span className="text-xs text-zinc-400">Fit: {v.suitability_score}/100 · {v.status}</span>
                      </div>
                      <div className="text-[11px] text-zinc-400">
                        {v.suitability_reason} {v.end_sec > v.start_sec ? `(${Math.round(v.end_sec - v.start_sec)}s cut)` : ""}
                        {(v.status === "queued" || v.status === "rendering") && (
                          <div className="text-[#FFE14D] mt-0.5">{v.stage_detail || "Processing..."}</div>
                        )}
                        {v.error_message && <div className="text-red-400 mt-0.5">{v.error_message}</div>}
                      </div>
                      {v.platform === "carousel" && v.carousel_slides?.length > 0 ? (
                        <div className="flex gap-2 overflow-x-auto pb-1">
                          {v.carousel_slides.map((s: string, si: number) => (
                            <a key={si} href={`${API_BASE}/api/media/raw/${s}?download=true`} className="shrink-0">
                              <img src={`${API_BASE}/api/media/raw/${s}`} alt={`Slide ${si + 1}`} className="h-44 w-auto rounded border border-zinc-800" />
                            </a>
                          ))}
                        </div>
                      ) : (
                        v.output_file && <video controls src={`${API_BASE}/api/media/raw/${v.output_file}`} className="w-full max-h-64 rounded bg-black" />
                      )}
                      <input
                        value={v.hook}
                        onChange={(e) => setMpItems((prev) => prev.map((ci) => ci.id === c.id ? { ...ci, variants: ci.variants.map((vi: any) => vi.id === v.id ? { ...vi, hook: e.target.value } : vi) } : ci))}
                        onBlur={() => patchVariant(v.id, { hook: v.hook })}
                        className="w-full bg-zinc-900 border border-zinc-800 rounded px-2.5 py-1 text-xs font-semibold"
                        placeholder="Platform Hook"
                      />
                      <textarea
                        rows={2}
                        value={v.caption}
                        onChange={(e) => setMpItems((prev) => prev.map((ci) => ci.id === c.id ? { ...ci, variants: ci.variants.map((vi: any) => vi.id === v.id ? { ...vi, caption: e.target.value } : vi) } : ci))}
                        onBlur={() => patchVariant(v.id, { caption: v.caption })}
                        className="w-full bg-zinc-900 border border-zinc-800 rounded px-2.5 py-1 text-xs"
                        placeholder="Platform Caption"
                      />
                      <div className="flex flex-wrap gap-2 text-xs">
                        <button
                          onClick={() => patchVariant(v.id, { approved: !v.approved })}
                          disabled={!v.approved && v.status !== "completed"}
                          className={`px-2.5 py-1 rounded font-semibold disabled:opacity-40 ${v.approved ? "bg-emerald-700" : "bg-zinc-800 hover:bg-zinc-700"}`}
                        >
                          {v.approved ? "Approved ✓" : "Approve → Library"}
                        </button>
                        {v.video_job_id && (
                          <button onClick={() => setTab("library")} className="px-2.5 py-1 rounded bg-[#E12033]/80 hover:bg-[#E12033] text-white font-semibold">
                            Schedule in Library →
                          </button>
                        )}
                        <button onClick={() => regenerateVariant(v.id)} className="px-2.5 py-1 rounded bg-zinc-800 hover:bg-zinc-700">Regenerate</button>
                        {v.output_file && v.platform !== "carousel" && (
                          <a href={`${API_BASE}/api/media/raw/${v.output_file}?download=true`} className="px-2.5 py-1 rounded bg-zinc-800 hover:bg-zinc-700">
                            Download
                          </a>
                        )}
                        <button onClick={() => deleteVariant(v.id)} className="ml-auto px-2.5 py-1 rounded bg-red-950/70 hover:bg-red-900 text-red-200">
                          Remove
                        </button>
                        {v.shared_master_from_id && <span className="text-[11px] text-zinc-400 self-center">Shared master</span>}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
              );
            })}
          </div>
        )}

        {/* 4. CONTENT LIBRARY */}
        {tab === "library" && (
          <div className="space-y-5">
            <div className="flex items-center justify-between">
              <h1 className="text-2xl font-bold">Content Library & Review</h1>
              <button onClick={approveAllVideos} className="bg-emerald-600 hover:bg-emerald-500 px-4 py-2 rounded-lg text-sm font-semibold">
                Approve All Completed
              </button>
            </div>
            <div className="grid md:grid-cols-2 gap-5">
              {jobs.map((j) => {
                const fileName = j.output_file ? j.output_file.split("/").pop() : "";
                return (
                  <div key={j.id} className="bg-zinc-900 border border-zinc-800 rounded-xl p-4 space-y-3">
                    <div className="flex justify-between items-center">
                      <span className="text-xs font-bold px-2 py-0.5 rounded bg-zinc-800">
                        #{String(j.post_number).padStart(2, "0")} · {j.format} · {j.duration_sec}s
                      </span>
                      <span className={`text-xs px-2 py-0.5 rounded ${j.approved ? "bg-emerald-700" : "bg-zinc-800"}`}>
                        {j.approved ? "Approved ✓" : j.status}
                      </span>
                    </div>

                    {j.output_file && (
                      j.output_file.endsWith(".png") || j.output_file.endsWith(".jpg") ? (
                        <img
                          src={`${API_BASE}/api/media/raw/${j.output_file}`}
                          alt={j.title}
                          className="w-full max-h-96 object-contain rounded-lg bg-black"
                        />
                      ) : (
                        <video
                          controls
                          poster={j.thumbnail_file ? `${API_BASE}/api/media/raw/${j.thumbnail_file}` : undefined}
                          src={`${API_BASE}/api/media/raw/${j.output_file}`}
                          className="w-full max-h-96 rounded-lg bg-black"
                        />
                      )
                    )}

                    <input
                      value={j.title}
                      onChange={(e) => setJobs((prev) => prev.map((x) => (x.id === j.id ? { ...x, title: e.target.value } : x)))}
                      onBlur={() => updateJob(j.id, { title: j.title })}
                      className="w-full bg-zinc-950 border border-zinc-800 rounded px-3 py-1.5 text-sm font-semibold"
                    />
                    <textarea
                      rows={3}
                      value={j.caption}
                      onChange={(e) => setJobs((prev) => prev.map((x) => (x.id === j.id ? { ...x, caption: e.target.value } : x)))}
                      onBlur={() => updateJob(j.id, { caption: j.caption })}
                      placeholder="Caption..."
                      className="w-full bg-zinc-950 border border-zinc-800 rounded px-3 py-1.5 text-xs"
                    />
                    <input
                      value={j.hashtags}
                      onChange={(e) => setJobs((prev) => prev.map((x) => (x.id === j.id ? { ...x, hashtags: e.target.value } : x)))}
                      onBlur={() => updateJob(j.id, { hashtags: j.hashtags })}
                      placeholder="#Hashtags..."
                      className="w-full bg-zinc-950 border border-zinc-800 rounded px-3 py-1.5 text-xs text-blue-300"
                    />

                    <div className="flex flex-wrap gap-2 text-xs">
                      <button
                        onClick={() => updateJob(j.id, { approved: !j.approved })}
                        className={`px-3 py-1.5 rounded-lg font-semibold ${j.approved ? "bg-emerald-700" : "bg-zinc-800 hover:bg-zinc-700"}`}
                      >
                        {j.approved ? "Approved ✓" : "Approve"}
                      </button>
                      {j.approved === 1 && (
                        <button
                          onClick={() => setScheduleJobId(j.id)}
                          className="px-3 py-1.5 rounded-lg bg-[#E12033] hover:bg-red-600 font-semibold"
                        >
                          Schedule on Instagram
                        </button>
                      )}
                      {j.output_file && (
                        <a
                          href={`${API_BASE}/api/media/raw/${j.output_file}?download=true`}
                          className="px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700"
                        >
                          Download MP4
                        </a>
                      )}
                      <button onClick={() => retryJob(j.id)} className="px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700">
                        Regenerate
                      </button>
                      <button
                        onClick={() => dismissJob(j.id)}
                        className="ml-auto px-3 py-1.5 rounded-lg bg-red-950/70 hover:bg-red-900 text-red-200 font-semibold"
                      >
                        Remove
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>

            {scheduleJobId && (
              <div className="fixed inset-0 bg-black/75 flex items-center justify-center p-4 z-50">
                <div className="bg-zinc-900 border border-zinc-700 rounded-xl p-6 max-w-md w-full space-y-4">
                  <h2 className="text-lg font-bold">Schedule Reel on Instagram</h2>
                  <div>
                    <label className="text-xs text-zinc-400 block mb-1">Instagram Account</label>
                    <select
                      value={scheduleAccountId}
                      onChange={(e) => setScheduleAccountId(Number(e.target.value))}
                      className="w-full bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-sm"
                    >
                      {accounts.map((a) => (
                        <option key={a.id} value={a.id}>@{a.username}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs text-zinc-400 block mb-1">Publish Date & Time</label>
                    <input
                      type="datetime-local"
                      value={scheduleAt}
                      onChange={(e) => setScheduleAt(e.target.value)}
                      className="w-full bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-sm"
                    />
                  </div>
                  <div className="flex justify-end gap-2">
                    <button onClick={() => setScheduleJobId(null)} className="px-4 py-2 rounded bg-zinc-800 text-sm">Cancel</button>
                    <button onClick={schedulePost} className="px-4 py-2 rounded bg-[#E12033] text-sm font-semibold">Schedule on Instagram</button>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* 5. INSTAGRAM SCHEDULER */}
        {tab === "scheduler" && (
          <div className="space-y-5">
            <h1 className="text-2xl font-bold">Instagram Scheduler & Calendar</h1>
            <div className="grid gap-3">
              {posts.map((p) => (
                <div key={p.id} className="bg-zinc-900 border border-zinc-800 rounded-xl p-4 flex items-center justify-between">
                  <div>
                    <div className="font-semibold">{p.video_title}</div>
                    <div className="text-xs text-zinc-400">
                      @{p.ig_username} · Scheduled: {new Date(p.scheduled_at).toLocaleString()}
                    </div>
                    {p.error_message && <div className="text-xs text-red-400 mt-1">{p.error_message}</div>}
                  </div>
                  <span className="text-xs uppercase px-2.5 py-1 rounded bg-zinc-800">{p.status}</span>
                </div>
              ))}
              {posts.length === 0 && <p className="text-sm text-zinc-400">No Instagram posts scheduled yet. Approve videos in Content Library first.</p>}
            </div>
          </div>
        )}

        {/* 6. IG REFERENCE PAGES */}
        {tab === "competitors" && (
          <div className="space-y-5">
            <h1 className="text-2xl font-bold">Instagram Reference & Competitor Pages</h1>
            <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4 flex flex-wrap gap-3">
              <input
                value={compUrl}
                onChange={(e) => setCompUrl(e.target.value)}
                placeholder="Instagram profile URL or @username..."
                className="flex-1 min-w-64 bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-sm"
              />
              <select value={compCat} onChange={(e) => setCompCat(e.target.value)} className="bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-sm">
                <option>Hip-Hop Media</option>
                <option>Rapper Fan Page</option>
                <option>Hip-Hop News</option>
                <option>Podcast Clipping Page</option>
                <option>Viral Rap Content</option>
              </select>
              <button onClick={addCompetitor} className="bg-[#E12033] hover:bg-red-600 px-4 py-2 rounded text-sm font-semibold">Add Page</button>
            </div>
            <div className="grid md:grid-cols-2 gap-4">
              {competitors.map((c) => (
                <div key={c.id} className="bg-zinc-900 border border-zinc-800 rounded-xl p-4 space-y-2">
                  <div className="flex justify-between items-start">
                    <div>
                      <a href={c.profile_url} target="_blank" rel="noreferrer" className="font-bold text-base hover:underline">@{c.username} ↗</a>
                      <div className="text-xs text-zinc-400">{c.category} · Metrics: {c.metrics_source}{c.followers_count ? ` · ${c.followers_count.toLocaleString()} followers` : ""}</div>
                    </div>
                    <button onClick={() => removeCompetitor(c.id)} className="text-xs text-red-400 hover:underline">Remove</button>
                  </div>
                  {c.frequent_artists?.length > 0 && <div className="text-xs text-zinc-300">Frequent artists: {c.frequent_artists.join(", ")}</div>}
                  {c.caption_patterns && <div className="text-xs text-zinc-400">{c.caption_patterns}</div>}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* 7. REELS UPLOAD & PUBLISHING TRACKER */}
        {tab === "tracker" && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h1 className="text-2xl font-bold">{activeAccount?.name || "Account"} — Reels Upload Tracker</h1>
                <p className="text-sm text-zinc-400">
                  Tracks generated & scheduled reels automatically, plus manual entries with date, caption, and original/uploaded links.
                </p>
              </div>
              <button
                onClick={() => refreshAll(targetDate, activeAccountId)}
                className="bg-zinc-800 hover:bg-zinc-700 px-3 py-2 rounded-lg text-xs font-semibold"
              >
                Sync Generated & Scheduled
              </button>
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4">
                <div className="text-xs text-zinc-400">Total Reels Tracked</div>
                <div className="text-2xl font-bold mt-1">{trackerData.total}</div>
              </div>
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4">
                <div className="text-xs text-zinc-400">Uploaded / Published</div>
                <div className="text-2xl font-bold text-emerald-400 mt-1">{trackerData.uploaded_count}</div>
              </div>
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4">
                <div className="text-xs text-zinc-400">Scheduled</div>
                <div className="text-2xl font-bold text-[#FFE14D] mt-1">{trackerData.scheduled_count}</div>
              </div>
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4">
                <div className="text-xs text-zinc-400">Generated (Ready)</div>
                <div className="text-2xl font-bold mt-1">{trackerData.generated_count}</div>
              </div>
            </div>

            {/* Manual Add Form */}
            <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5 space-y-3">
              <h2 className="font-bold text-sm">Add Reel Entry Manually</h2>
              <div className="grid md:grid-cols-4 gap-3">
                <input
                  type="date"
                  value={trackerForm.date || targetDate}
                  onChange={(e) => setTrackerForm({ ...trackerForm, date: e.target.value })}
                  className="bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-xs"
                />
                <select
                  value={trackerForm.platform}
                  onChange={(e) => setTrackerForm({ ...trackerForm, platform: e.target.value })}
                  className="bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-xs"
                >
                  <option value="instagram">Instagram</option>
                  <option value="youtube_shorts">YouTube Shorts</option>
                  <option value="tiktok">TikTok</option>
                  <option value="x">X (Twitter)</option>
                  <option value="facebook">Facebook</option>
                </select>
                <input
                  value={trackerForm.title}
                  onChange={(e) => setTrackerForm({ ...trackerForm, title: e.target.value })}
                  placeholder="Reel Title / Topic *"
                  className="bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-xs md:col-span-2"
                />
                <input
                  value={trackerForm.original_link}
                  onChange={(e) => setTrackerForm({ ...trackerForm, original_link: e.target.value })}
                  placeholder="Original Source / Reel Link (URL)"
                  className="bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-xs md:col-span-2"
                />
                <input
                  value={trackerForm.uploaded_link}
                  onChange={(e) => setTrackerForm({ ...trackerForm, uploaded_link: e.target.value })}
                  placeholder="Uploaded Reel URL (optional)"
                  className="bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-xs"
                />
                <select
                  value={trackerForm.status}
                  onChange={(e) => setTrackerForm({ ...trackerForm, status: e.target.value })}
                  className="bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-xs"
                >
                  <option value="uploaded">Uploaded</option>
                  <option value="published">Published</option>
                  <option value="scheduled">Scheduled</option>
                  <option value="generated">Generated</option>
                </select>
              </div>
              <div className="flex flex-wrap gap-3 items-center">
                <textarea
                  rows={2}
                  value={trackerForm.caption}
                  onChange={(e) => setTrackerForm({ ...trackerForm, caption: e.target.value })}
                  placeholder="Caption & hashtags..."
                  className="flex-1 min-w-64 bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-xs"
                />
                <button onClick={addTrackerEntry} className="bg-[#E12033] hover:bg-red-600 px-4 py-2 rounded-lg text-xs font-bold">
                  + Add Reel
                </button>
              </div>
            </div>

            {/* Columnar Tracker Table */}
            <div className="bg-zinc-900 border border-zinc-800 rounded-xl overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-zinc-950 border-b border-zinc-800 text-zinc-400 uppercase">
                  <tr>
                    <th className="px-3 py-3">Date</th>
                    <th className="px-3 py-3">Platform</th>
                    <th className="px-3 py-3">Title</th>
                    <th className="px-3 py-3 min-w-[220px]">Caption</th>
                    <th className="px-3 py-3">Original Link</th>
                    <th className="px-3 py-3">Uploaded / Video</th>
                    <th className="px-3 py-3">Status</th>
                    <th className="px-3 py-3">Source</th>
                    <th className="px-3 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800">
                  {trackerData.entries.map((row) => (
                    <tr key={row.id} className="hover:bg-zinc-950/60 align-top">
                      <td className="px-3 py-2.5 whitespace-nowrap text-zinc-300">{row.date}</td>
                      <td className="px-3 py-2.5 whitespace-nowrap uppercase font-semibold text-[#ff6b78]">{row.platform.replace("_", " ")}</td>
                      <td className="px-3 py-2.5 font-medium max-w-[200px]">{row.title}</td>
                      <td className="px-3 py-2.5 max-w-[260px]">
                        <textarea
                          rows={2}
                          value={row.caption || ""}
                          onChange={(e) => setTrackerData((prev) => ({
                            ...prev,
                            entries: prev.entries.map((x) => (x.id === row.id ? { ...x, caption: e.target.value } : x)),
                          }))}
                          onBlur={() => updateTrackerEntry(row.id, { caption: row.caption })}
                          className="w-full bg-zinc-950 border border-zinc-800 rounded px-2 py-1 text-[11px] text-zinc-300"
                        />
                      </td>
                      <td className="px-3 py-2.5 max-w-[160px]">
                        <input
                          value={row.original_link || ""}
                          onChange={(e) => setTrackerData((prev) => ({
                            ...prev,
                            entries: prev.entries.map((x) => (x.id === row.id ? { ...x, original_link: e.target.value } : x)),
                          }))}
                          onBlur={() => updateTrackerEntry(row.id, { original_link: row.original_link })}
                          placeholder="Paste original link..."
                          className="w-full bg-zinc-950 border border-zinc-800 rounded px-2 py-1 text-[11px]"
                        />
                        {row.original_link && (
                          <a href={row.original_link} target="_blank" rel="noreferrer" className="text-[11px] text-blue-400 underline inline-block mt-1">
                            Open Original ↗
                          </a>
                        )}
                      </td>
                      <td className="px-3 py-2.5 max-w-[160px]">
                        <input
                          value={row.uploaded_link || ""}
                          onChange={(e) => setTrackerData((prev) => ({
                            ...prev,
                            entries: prev.entries.map((x) => (x.id === row.id ? { ...x, uploaded_link: e.target.value } : x)),
                          }))}
                          onBlur={() => updateTrackerEntry(row.id, { uploaded_link: row.uploaded_link })}
                          placeholder="Paste uploaded URL..."
                          className="w-full bg-zinc-950 border border-zinc-800 rounded px-2 py-1 text-[11px]"
                        />
                        <div className="flex gap-2 mt-1">
                          {row.uploaded_link && (
                            <a href={row.uploaded_link} target="_blank" rel="noreferrer" className="text-[11px] text-emerald-400 underline">
                              View Post ↗
                            </a>
                          )}
                          {row.output_file && (
                            <a href={`${API_BASE}/api/media/raw/${row.output_file}`} target="_blank" rel="noreferrer" className="text-[11px] text-zinc-400 underline">
                              Local Video ↗
                            </a>
                          )}
                        </div>
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <select
                          value={row.status}
                          onChange={(e) => updateTrackerEntry(row.id, { status: e.target.value })}
                          className="bg-zinc-950 border border-zinc-800 rounded px-2 py-1 text-[11px]"
                        >
                          <option value="generated">Generated</option>
                          <option value="scheduled">Scheduled</option>
                          <option value="uploaded">Uploaded</option>
                          <option value="published">Published</option>
                        </select>
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${row.source_type === "auto" ? "bg-indigo-950 text-indigo-300" : "bg-zinc-800 text-zinc-300"}`}>
                          {row.source_type === "auto" ? "Auto" : "Manual"}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 text-right whitespace-nowrap">
                        <button
                          onClick={() => deleteTrackerEntry(row.id)}
                          className="px-2.5 py-1 rounded bg-red-950/70 hover:bg-red-900 text-red-200 font-semibold"
                        >
                          Remove
                        </button>
                      </td>
                    </tr>
                  ))}
                  {trackerData.entries.length === 0 && (
                    <tr>
                      <td colSpan={9} className="px-4 py-8 text-center text-zinc-400">
                        No reels tracked for {activeAccount?.name || "this account"} yet. Generate/schedule reels or add one manually above.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* 8. HIFFI ANALYTICS */}
        {tab === "analytics" && (
          <div className="space-y-5">
            <div className="flex items-center justify-between">
              <h1 className="text-2xl font-bold">Hiffi Performance Insights</h1>
              <button onClick={syncHiffiInsights} className="bg-[#E12033] hover:bg-red-600 px-4 py-2 rounded-lg text-sm font-semibold">Sync Hiffi Reels</button>
            </div>
            <div className="grid grid-cols-3 gap-4">
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4"><div className="text-xs text-zinc-400">Avg Views</div><div className="text-2xl font-bold">{(hiffiInsights.avg_views || 0).toLocaleString()}</div></div>
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4"><div className="text-xs text-zinc-400">Avg Engagement</div><div className="text-2xl font-bold">{hiffiInsights.avg_engagement_rate || 0}%</div></div>
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4"><div className="text-xs text-zinc-400">Synced Reels</div><div className="text-2xl font-bold">{hiffiInsights.reels?.length || 0}</div></div>
            </div>
            {hiffiInsights.top_artists?.length > 0 && (
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4 space-y-2">
                <h2 className="font-bold text-sm">Top Performing Rappers on Hiffi</h2>
                <div className="flex flex-wrap gap-2">
                  {hiffiInsights.top_artists.map((a: any) => (
                    <span key={a.artist} className="text-xs px-2.5 py-1 rounded bg-zinc-800">{a.artist} · {a.avg_views.toLocaleString()} avg views</span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* 9. RESEARCH INTELLIGENCE */}
        {tab === "intelligence" && (
          <div className="space-y-5">
            <h1 className="text-2xl font-bold">Research Intelligence (3-Source Model)</h1>
            <div className="grid grid-cols-3 gap-4">
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4"><div className="text-xs text-zinc-400">Competitor Pages</div><div className="text-2xl font-bold">{intelSummary.competitor_count || 0}</div></div>
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4"><div className="text-xs text-zinc-400">Analyzed Viral Reels</div><div className="text-2xl font-bold">{intelSummary.analyzed_reels_count || 0}</div></div>
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4"><div className="text-xs text-zinc-400">Hiffi Reels Learned</div><div className="text-2xl font-bold">{intelSummary.hiffi_reels_count || 0}</div></div>
            </div>
            <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4 space-y-2">
              <h2 className="font-bold text-sm">Weighted Trending Artists Across All 3 Sources</h2>
              <div className="flex flex-wrap gap-2">
                {(intelSummary.trending_artists || []).map((a: any) => (
                  <span key={a.artist} className="text-xs px-2.5 py-1 rounded bg-[#E12033]/20 text-[#ff6b78]">{a.artist} (weight {a.weight})</span>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* 10. PUBLISHING HISTORY */}
        {tab === "history" && (
          <div className="space-y-5">
            <h1 className="text-2xl font-bold">Publishing History ({historyEntries.length} records)</h1>
            <div className="space-y-2">
              {historyEntries.slice().reverse().map((h, i) => (
                <div key={i} className="bg-zinc-900 border border-zinc-800 rounded-lg p-3 flex justify-between text-sm">
                  <div>
                    <span className="text-xs px-2 py-0.5 rounded bg-zinc-800 mr-2">{h.format}</span>
                    <span className="font-medium">{h.title}</span>
                  </div>
                  <span className="text-xs text-zinc-400">{h.date} · {h.file}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* 7. SETTINGS & INTEGRATIONS */}
        {tab === "settings" && (
          <div className="space-y-6 max-w-2xl">
            <h1 className="text-2xl font-bold">Settings & Integrations</h1>
            <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5 space-y-3">
              <h2 className="font-bold">Connect Instagram Professional Account (Meta Graph API)</h2>
              <p className="text-xs text-zinc-400">
                Paste a Meta User Access Token with <code>instagram_basic</code>, <code>instagram_content_publish</code>, and <code>pages_show_list</code> permissions.
              </p>
              <div className="flex gap-2">
                <input
                  type="password"
                  value={igToken}
                  onChange={(e) => setIgToken(e.target.value)}
                  placeholder="Paste Meta Graph API Access Token..."
                  className="flex-1 bg-zinc-950 border border-zinc-700 rounded px-3 py-2 text-sm"
                />
                <button onClick={connectInstagram} className="bg-[#E12033] px-4 py-2 rounded text-sm font-semibold">Connect</button>
              </div>
              <div className="text-xs text-zinc-300">
                Connected accounts: {accounts.length ? accounts.map((a) => `@${a.username}`).join(", ") : "None yet"}
              </div>
            </div>

            {settings && (
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5 space-y-2 text-xs">
                <h2 className="font-bold text-sm">Active settings.toml</h2>
                <pre className="bg-zinc-950 p-3 rounded overflow-x-auto text-zinc-300">{JSON.stringify({ page: settings.page, daily_mix: settings.daily_mix, recaps: settings.recaps }, null, 2)}</pre>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
