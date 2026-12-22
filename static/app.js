let state = {
  profile: null,
  activeTailorJob: null,
  profileJsonMode: false,
  verdictFilter: "apply", // apply | check | blocked | all
  jobs: [],
  selectedJobId: null,
};

const ELIG_BADGE_MAP = {
  india_location: ["India", "badge-good"],
  india_remote: ["India Remote", "badge-good"],
  worldwide_remote: ["Worldwide Remote", "badge-info"],
  visa_sponsorship: ["Visa Sponsorship", "badge-info"],
  region_locked: ["Region-Locked", "badge-bad"],
  language_mismatch: ["Language", "badge-bad"],
  clearance_locked: ["Clearance", "badge-bad"],
  off_target_role: ["Off-Target", "badge-muted"],
  unclear: ["Check Loc", "badge-warn"],
};

const STATUS_OPTIONS = ["new", "saved", "applied", "oa", "interview", "offer", "rejected", "skipped"];

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(err || `HTTP ${res.status}`);
  }
  return res.json();
}

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function verdictOf(job) {
  const key = job.verdict || (!job.is_eligible ? "blocked" : (job.eligibility_tag === "unclear" || job.match_score < 45 ? "check" : "apply"));
  const cls = key === "blocked" ? "badge-bad" : (key === "check" ? "badge-warn" : "badge-good");
  const label = job.verdict_label || (key === "blocked" ? "Blocked" : (key === "check" ? "Check" : "Apply"));
  return { key, label, cls, reason: job.verdict_reason || job.eligibility_reason || "" };
}

function initTabs() {
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      const tab = btn.dataset.tab;
      document.getElementById(`tab-${tab}`).classList.add("active");
      if (tab === "tracker") loadTracker();
      if (tab === "gaps") loadSkillGaps();
      if (tab === "jobs") loadJobs();
    });
  });
}

async function loadHealth() {
  const badge = document.getElementById("ollama-badge");
  try {
    const data = await api("/api/health");
    if (data.ollama && data.ollama.available) {
      badge.textContent = `Ollama: ${data.ollama.default_model || "ready"}`;
      badge.className = "badge badge-good";
    } else {
      badge.textContent = "Ollama: offline";
      badge.className = "badge badge-muted";
    }
  } catch {
    badge.textContent = "Offline";
    badge.className = "badge badge-bad";
  }
}

async function loadStats() {
  const s = await api("/api/stats");
  const saved = s.by_status.saved || 0;
  const applied = s.by_status.applied || 0;
  const oaInt = (s.by_status.oa || 0) + (s.by_status.interview || 0);
  const tracked = saved + applied + oaInt + (s.by_status.offer || 0) + (s.by_status.rejected || 0);
  document.getElementById("stat-total").textContent = s.total_jobs;
  document.getElementById("stat-eligible").textContent = s.eligible_jobs;
  document.getElementById("stat-saved").textContent = saved;
  document.getElementById("stat-applied").textContent = applied;
  document.getElementById("stat-interview").textContent = oaInt;
  document.getElementById("nav-elig-count").textContent = s.eligible_jobs;
  document.getElementById("nav-tracked-count").textContent = tracked;
}

function populateTrackSelects() {
  const tracks = (state.profile && state.profile.role_tracks) || [];
  ["filter-track", "gaps-track", "tailor-track"].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    const isTailor = id === "tailor-track";
    el.innerHTML = isTailor ? "" : `<option value="">All Tracks</option>`;
    tracks.forEach((t) => {
      const opt = document.createElement("option");
      opt.value = t.id;
      opt.textContent = t.name;
      el.appendChild(opt);
    });
  });
}

function populateProfileForm(p) {
  const id = p.identity || {};
  const pref = p.preferences || {};
  document.getElementById("pf-name").value = id.full_name || "";
  document.getElementById("pf-email").value = id.email || "";
  document.getElementById("pf-phone").value = id.phone || "";
  document.getElementById("pf-location").value = id.location || "";
  document.getElementById("pf-linkedin").value = id.linkedin || "";
  document.getElementById("pf-github").value = id.github || "";
  document.getElementById("pf-summary").value = id.summary || "";
  document.getElementById("pf-exp-level").value = pref.experience_level || "fresher";
  document.getElementById("pf-max-yrs").value = pref.max_years_required ?? 1;
  document.getElementById("pf-country").value = pref.home_country || "India";
  document.getElementById("pf-langs").value = (pref.spoken_languages || ["English"]).join(", ");
  document.getElementById("pf-cities").value = (pref.preferred_cities || []).join(", ");
  document.getElementById("pf-india-remote").checked = pref.include_india_remote !== false;
  document.getElementById("pf-world-remote").checked = pref.include_worldwide_remote !== false;
  document.getElementById("pf-visa").checked = pref.include_visa_sponsorship !== false;

  const grid = document.getElementById("pf-skills-grid");
  grid.innerHTML = Object.entries(p.skills || {})
    .map(
      ([k, arr]) => `
        <div class="row wrap gap-xs w-full">
          <label class="muted small" style="width:180px; font-weight:600;">${esc(k.replace(/_/g, " "))}</label>
          <input class="input pf-skill-input flex-1" data-group="${esc(k)}" value="${esc((arr || []).join(", "))}" />
        </div>`
    )
    .join("");
}

function readProfileFromForm() {
  const base = JSON.parse(JSON.stringify(state.profile || {}));
  base.identity = {
    ...(base.identity || {}),
    full_name: document.getElementById("pf-name").value.trim(),
    email: document.getElementById("pf-email").value.trim(),
    phone: document.getElementById("pf-phone").value.trim(),
    location: document.getElementById("pf-location").value.trim(),
    linkedin: document.getElementById("pf-linkedin").value.trim(),
    github: document.getElementById("pf-github").value.trim(),
    summary: document.getElementById("pf-summary").value.trim(),
  };
  const splitList = (id) => document.getElementById(id).value.split(",").map((s) => s.trim()).filter(Boolean);
  base.preferences = {
    ...(base.preferences || {}),
    experience_level: document.getElementById("pf-exp-level").value,
    max_years_required: parseInt(document.getElementById("pf-max-yrs").value || "1", 10),
    home_country: document.getElementById("pf-country").value.trim() || "India",
    spoken_languages: splitList("pf-langs"),
    preferred_cities: splitList("pf-cities"),
    include_india_remote: document.getElementById("pf-india-remote").checked,
    include_worldwide_remote: document.getElementById("pf-world-remote").checked,
    include_visa_sponsorship: document.getElementById("pf-visa").checked,
  };
  const skills = { ...(base.skills || {}) };
  document.querySelectorAll(".pf-skill-input").forEach((el) => {
    skills[el.dataset.group] = el.value.split(",").map((s) => s.trim()).filter(Boolean);
  });
  base.skills = skills;
  return base;
}

function toggleProfileMode() {
  state.profileJsonMode = !state.profileJsonMode;
  const formView = document.getElementById("profile-form-view");
  const jsonEl = document.getElementById("profile-json");
  const btn = document.getElementById("btn-toggle-json");
  if (state.profileJsonMode) {
    jsonEl.value = JSON.stringify(readProfileFromForm(), null, 2);
    formView.classList.add("hidden");
    jsonEl.classList.remove("hidden");
    btn.textContent = "Form Editor";
  } else {
    try {
      const parsed = JSON.parse(jsonEl.value);
      state.profile = parsed;
      populateProfileForm(parsed);
    } catch {}
    jsonEl.classList.add("hidden");
    formView.classList.remove("hidden");
    btn.textContent = "Raw JSON";
  }
}

async function uploadProfilePdf(e) {
  const file = e.target.files && e.target.files[0];
  if (!file) return;
  const status = document.getElementById("profile-status");
  status.textContent = "Parsing PDF resume...";
  const fd = new FormData();
  fd.append("file", file);
  try {
    const res = await fetch("/api/profile/import-pdf", { method: "POST", body: fd });
    if (!res.ok) throw new Error(await res.text());
    const { extracted } = await res.json();
    const p = readProfileFromForm();
    if (extracted.full_name && (!p.identity.full_name || p.identity.full_name === "Your Name")) {
      p.identity.full_name = extracted.full_name;
    }
    if (extracted.email) p.identity.email = extracted.email;
    if (extracted.phone) p.identity.phone = extracted.phone;
    if (extracted.github) p.identity.github = extracted.github;
    if (extracted.linkedin) p.identity.linkedin = extracted.linkedin;
    const existing = new Set(Object.values(p.skills || {}).flat().map((s) => String(s).toLowerCase()));
    p.skills = p.skills || {};
    p.skills.confirmed_extra = p.skills.confirmed_extra || [];
    let added = 0;
    (extracted.skills || []).forEach((s) => {
      if (!existing.has(s.toLowerCase())) {
        p.skills.confirmed_extra.push(s);
        existing.add(s.toLowerCase());
        added++;
      }
    });
    state.profile = p;
    populateProfileForm(p);
    document.getElementById("profile-json").value = JSON.stringify(p, null, 2);
    status.textContent = `Imported ${extracted.skills.length} skills (${added} new). Review & click Save & Re-score.`;
  } catch (err) {
    status.textContent = `Import failed: ${err.message}`;
  } finally {
    e.target.value = "";
  }
}

async function loadProfile() {
  const data = await api("/api/profile");
  state.profile = data.profile;
  document.getElementById("profile-json").value = JSON.stringify(data.profile, null, 2);
  populateProfileForm(data.profile);
  populateTrackSelects();
}

async function saveProfile() {
  const status = document.getElementById("profile-status");
  try {
    const parsed = state.profileJsonMode
      ? JSON.parse(document.getElementById("profile-json").value)
      : readProfileFromForm();
    const data = await api("/api/profile", { method: "PUT", body: JSON.stringify(parsed) });
    state.profile = data.profile;
    document.getElementById("profile-json").value = JSON.stringify(data.profile, null, 2);
    populateProfileForm(data.profile);
    populateTrackSelects();
    status.textContent = `Saved! Re-scored ${data.rescored_jobs} jobs (${data.flat_skills.length} skills).`;
    await loadStats();
    await loadJobs();
  } catch (e) {
    status.textContent = `Error: ${e.message}`;
  }
}

function formatPayOnce(salary, comp) {
  const raw = String(salary || "").trim();
  const fallback = String(comp || "").trim();
  const src = raw || fallback;
  if (!src) return "";

  const m = raw.match(/^(INR|₹|Rs\.?)\s*([\d,.]+)\s*[-–]\s*([\d,.]+)$/i);
  if (m) {
    const a = Math.round(parseFloat(m[2].replace(/,/g, "")));
    const b = Math.round(parseFloat(m[3].replace(/,/g, "")));
    if (!Number.isNaN(a) && !Number.isNaN(b)) {
      const isMonthly = /per\s+month|\/mo|p\.?m/i.test(fallback) || (a > 0 && a <= 80000);
      const isYearly = /per\s+year|\/yr|p\.?a\.?|lpa|annum/i.test(fallback) || a >= 150000;
      const unit = isMonthly && !isYearly ? " / month" : (isYearly ? " / year" : "");
      return a === b
        ? `₹${a.toLocaleString("en-IN")}${unit}`
        : `₹${a.toLocaleString("en-IN")}–₹${b.toLocaleString("en-IN")}${unit}`;
    }
  }
  return src;
}

function formatSkillScore(job) {
  const matched = (job.matched_skills || []).length;
  const total = matched + (job.missing_skills || []).length;
  if (total === 0) return "No skills";
  if (total <= 5) return `${matched} of ${total} listed`;
  return `${Math.round(job.match_score)}%`;
}

function renderJobRow(job) {
  const v = verdictOf(job);
  const scoreClass = job.match_score >= 65 ? "score-high" : job.match_score < 40 ? "score-low" : "";
  const selected = state.selectedJobId === job.id ? "selected" : "";
  const fm = job.fresher_meta || {};
  const payText = formatPayOnce(job.salary, fm.compensation);
  const scam = fm.scam_flags && fm.scam_flags.length ? `<span class="badge badge-bad">⚠ Scam</span>` : "";
  return `
    <div class="job-row ${selected}" onclick="selectJob(${job.id})">
      <div class="row-between gap-xs">
        <div class="job-row-title">${esc(job.title)}</div>
        <span class="score-pill ${scoreClass}">${esc(formatSkillScore(job))}</span>
      </div>
      <div class="job-row-meta">${esc(job.company)} • ${esc(job.location || "Remote")}</div>
      <div class="badges">
        <span class="badge ${v.cls}">${v.label}</span>
        <span class="badge badge-muted">${esc(job.seniority_tag)}</span>
        ${payText ? `<span class="badge badge-good">${esc(payText)}</span>` : ""}
        ${scam}
      </div>
    </div>
  `;
}

function renderRequirementsBreakdown(reqs) {
  if (!reqs) return "";
  const chip = (arr, cls, prefix) =>
    (arr || []).map((s) => `<span class="chip ${cls}">${prefix} ${esc(s)}</span>`).join("");
  const mustHtml = chip(reqs.must_have_matched, "chip-match", "✓") + chip(reqs.must_have_missing, "chip-miss", "!");
  const niceHtml = chip(reqs.nice_matched, "chip-match", "✓") + chip(reqs.nice_missing, "badge-muted", "+");
  return `
    <div class="small"><strong>Must-Have:</strong><div class="skills-row">${mustHtml || `<span class="muted">Not separated in JD</span>`}</div></div>
    <div class="small mt-xs"><strong>Nice-to-Have:</strong><div class="skills-row">${niceHtml || `<span class="muted">None listed</span>`}</div></div>
  `;
}

async function selectJob(jobId, openMobile = true) {
  state.selectedJobId = jobId;
  document.querySelectorAll(".job-row").forEach((el) => el.classList.remove("selected"));
  const data = await api(`/api/jobs/${jobId}`);
  const job = data.job;
  const v = verdictOf(job);
  const [eligLabel, eligClass] = ELIG_BADGE_MAP[job.eligibility_tag] || ["Unclear", "badge-muted"];
  const fm = data.fresher_meta || {};
  const metaBadges = [];
  const payText = formatPayOnce(job.salary, fm.compensation);
  if (payText) metaBadges.push(`<span class="badge badge-good">${esc(payText)}</span>`);
  if (fm.passout_years && fm.passout_years.length) metaBadges.push(`<span class="badge badge-info">Batch: ${esc(fm.passout_years.join("/"))}</span>`);
  if (fm.cgpa_cutoff) metaBadges.push(`<span class="badge badge-muted">${esc(fm.cgpa_cutoff)}</span>`);
  if (fm.backlogs) metaBadges.push(`<span class="badge badge-muted">${esc(fm.backlogs)}</span>`);
  if (fm.service_bond) metaBadges.push(`<span class="badge badge-warn" title="${esc(fm.service_bond)}">Bond: ${esc(fm.service_bond)}</span>`);
  if (fm.scam_flags && fm.scam_flags.length) {
    metaBadges.push(`<span class="badge badge-bad">⚠ Scam Warning: ${esc(fm.scam_flags.map((f) => f.flag).join(", "))}</span>`);
  }

  const evidenceHtml = (data.evidence || [])
    .map((ev) => {
      const icon = ev.status === "reject" ? "✕" : "✓";
      const clr = ev.status === "reject" ? "#fca5a5" : "#86efac";
      return `<div class="small" style="color:${clr};">${icon} <strong>${esc(ev.rule)}:</strong> ${esc(ev.sentence)}</div>`;
    })
    .join("");

  const statusOptions = STATUS_OPTIONS.map(
    (st) => `<option value="${st}" ${job.status === st ? "selected" : ""}>${st.toUpperCase()}</option>`
  ).join("");

  const matched = job.matched_skills || [];
  const missing = job.missing_skills || [];
  const detailEl = document.getElementById("job-detail");
  detailEl.innerHTML = `
    <button class="btn btn-secondary mobile-back" onclick="closeMobileDetail()">← Back to jobs</button>
    <div class="row-between wrap gap-xs">
      <div>
        <h3>${esc(job.title)}</h3>
        <div class="muted small">${esc(job.company)} • ${esc(job.location || "Remote")} • ${esc(job.source)}</div>
      </div>
      <span class="score-pill ${job.match_score >= 65 ? "score-high" : ""}">${esc(formatSkillScore(job))}</span>
    </div>

    <div class="badges mt-xs">
      <span class="badge ${v.cls}">${v.label}</span>
      <span class="badge ${eligClass}">${eligLabel}</span>
      <span class="badge badge-muted">${esc(job.best_track_name || "General")}</span>
      <span class="badge badge-muted">${esc(job.seniority_tag)}${job.years_required !== null ? ` (${job.years_required}+ yrs)` : ""}</span>
      <span class="badge badge-info">${matched.length} of ${matched.length + missing.length} listed</span>
      ${metaBadges.join("")}
    </div>

    <div class="row wrap gap-xs mt-sm">
      <button class="btn btn-primary" onclick="openTailorModal(${job.id})">Resume Studio</button>
      ${job.url ? `<a class="btn btn-secondary" href="${esc(job.url)}" target="_blank" rel="noopener">Open Posting ↗</a>` : ""}
      <select class="input input-sm" onchange="updateJobStatus(${job.id}, this.value)">${statusOptions}</select>
      <button class="btn-icon" title="Delete job" onclick="deleteJob(${job.id})">🗑</button>
    </div>

    <div class="subcard mt-sm">
      <strong class="small">Why this verdict?</strong>
      <div class="mt-xs">${evidenceHtml || `<span class="muted small">${esc(job.eligibility_reason || "No rule triggered")}</span>`}</div>
    </div>

    <div class="subcard mt-xs">
      ${renderRequirementsBreakdown(data.requirements)}
    </div>

    <div class="mt-sm">
      <strong class="small">Job Description</strong>
      <div class="jd-text mt-xs">${esc(job.description || "(No description stored)")}</div>
    </div>
  `;

  if (openMobile && window.innerWidth <= 860) {
    document.getElementById("split-view").classList.add("show-detail");
    document.getElementById("tab-jobs").classList.add("detail-open");
  }
  // Highlight matching row
  document.getElementById("jobs-list").innerHTML = state.jobs.map(renderJobRow).join("");
}

function closeMobileDetail() {
  document.getElementById("split-view").classList.remove("show-detail");
  document.getElementById("tab-jobs").classList.remove("detail-open");
}

async function loadJobs() {
  const params = new URLSearchParams({ limit: "250" });
  const q = document.getElementById("filter-q").value.trim();
  const elig = document.getElementById("filter-eligibility").value;
  const sen = document.getElementById("filter-seniority").value;
  const track = document.getElementById("filter-track").value;
  if (q) params.set("q", q);
  if (elig) params.set("eligibility_tag", elig);
  if (sen) params.set("seniority_tag", sen);
  if (track) params.set("track_id", track);

  const data = await api(`/api/jobs?${params.toString()}`);
  const counts = data.verdict_counts || { apply: 0, check: 0, blocked: 0 };
  document.getElementById("nav-elig-count").textContent = counts.apply || 0;
  document.getElementById("stat-eligible").textContent = counts.apply || 0;
  let filtered = data.jobs;
  if (state.verdictFilter !== "all") {
    filtered = filtered.filter((j) => verdictOf(j).key === state.verdictFilter);
  }
  state.jobs = filtered;

  const listEl = document.getElementById("jobs-list");
  if (!filtered.length) {
    listEl.innerHTML = `<div class="empty">No jobs in <strong>${esc(state.verdictFilter)}</strong>. Click <strong>Fetch New ▾</strong> or switch verdict filter.</div>`;
    document.getElementById("job-detail").innerHTML = `<div class="empty">No job selected.</div>`;
    return;
  }

  listEl.innerHTML = filtered.map(renderJobRow).join("");
  const keepSelected = filtered.some((j) => j.id === state.selectedJobId);
  if (!keepSelected && window.innerWidth > 860) {
    await selectJob(filtered[0].id, false);
  }
}

async function loadTracker() {
  const filter = document.getElementById("tracker-status-filter").value;
  const data = await api("/api/jobs?limit=300");
  const tracked = data.jobs.filter((j) =>
    filter ? j.status === filter : !["new", "skipped"].includes(j.status)
  );
  const container = document.getElementById("tracker-list");
  if (!tracked.length) {
    container.innerHTML = `<div class="card empty">No tracked applications yet. Change any job status to <strong>SAVED</strong> or <strong>APPLIED</strong>.</div>`;
    return;
  }
  container.innerHTML = tracked.map((job) => {
    const statusOpts = STATUS_OPTIONS.map(
      (st) => `<option value="${st}" ${job.status === st ? "selected" : ""}>${st.toUpperCase()}</option>`
    ).join("");
    return `
      <div class="card row-between wrap gap-sm">
        <div>
          <strong>${esc(job.title)}</strong>
          <div class="muted small">${esc(job.company)} • ${esc(job.location || "Remote")} • Match: ${Math.round(job.match_score)}%</div>
        </div>
        <div class="row wrap gap-xs">
          <select class="input input-sm" onchange="updateJobStatus(${job.id}, this.value)">${statusOpts}</select>
          <button class="btn btn-primary" onclick="openTailorModal(${job.id})">Resume Studio</button>
          ${job.url ? `<a class="btn btn-secondary" href="${esc(job.url)}" target="_blank" rel="noopener">Open ↗</a>` : ""}
        </div>
      </div>
    `;
  }).join("");
}

async function loadSkillGaps() {
  const track = document.getElementById("gaps-track").value;
  const params = new URLSearchParams({ eligible_only: "true" });
  if (track) params.set("track_id", track);
  const data = await api(`/api/skill-gaps?${params.toString()}`);
  const container = document.getElementById("gaps-list");
  if (!data.skill_gaps.length) {
    container.innerHTML = `<div class="empty">Fetch jobs first to see missing skill frequencies.</div>`;
    return;
  }
  container.innerHTML =
    `<p class="muted small mb-xs">Analyzed <strong>${data.jobs_analyzed}</strong> eligible jobs.</p>` +
    data.skill_gaps.map((g) => `
      <div class="gap-row">
        <div><strong>${esc(g.skill)}</strong><div class="muted small">${esc((g.top_tracks || []).join(", "))}</div></div>
        <div class="bar-bg"><div class="bar-fill" style="width:${Math.min(100, g.percent_of_jobs)}%"></div></div>
        <div class="muted small" style="text-align:right">${g.count}/${data.jobs_analyzed} (${g.percent_of_jobs}%)</div>
      </div>
    `).join("");
}

async function fetchLiveJobs() {
  const btn = document.getElementById("btn-fetch");
  const status = document.getElementById("fetch-status");
  const sources = [];
  ["remotive", "arbeitnow", "remoteok", "jobicy", "himalayas", "greenhouse", "lever", "ashby", "jobspy"].forEach((s) => {
    const el = document.getElementById(`src-${s}`);
    if (el && el.checked) sources.push(s);
  });
  const query = document.getElementById("fetch-query").value.trim();
  btn.disabled = true;
  status.textContent = "Fetching sources in parallel...";
  try {
    const res = await api("/api/jobs/fetch", {
      method: "POST",
      body: JSON.stringify({ query, sources, limit_per_source: 25 }),
    });
    const details = Object.entries(res.sources)
      .map(([k, v]) => (v.error ? `${k}: err` : `${k}: ${v.fetched}`))
      .join(" | ");
    status.textContent = `Added ${res.summary.inserted} new, updated ${res.summary.updated}. (${details})`;
    await loadStats();
    await loadJobs();
  } catch (e) {
    status.textContent = `Fetch failed: ${e.message}`;
  } finally {
    btn.disabled = false;
  }
}

async function updateJobStatus(jobId, status) {
  await api(`/api/jobs/${jobId}`, { method: "PATCH", body: JSON.stringify({ status }) });
  await loadStats();
}

async function deleteJob(jobId) {
  await api(`/api/jobs/${jobId}`, { method: "DELETE" });
  if (state.selectedJobId === jobId) state.selectedJobId = null;
  await loadStats();
  await loadJobs();
}

function openManualModal() {
  document.getElementById("m-error").textContent = "";
  document.getElementById("manual-modal").classList.remove("hidden");
}
function closeManualModal() { document.getElementById("manual-modal").classList.add("hidden"); }

async function submitManualJob() {
  const errEl = document.getElementById("m-error");
  errEl.textContent = "";
  const payload = {
    title: document.getElementById("m-title").value.trim(),
    company: document.getElementById("m-company").value.trim(),
    location: document.getElementById("m-location").value.trim(),
    url: document.getElementById("m-url").value.trim(),
    description: document.getElementById("m-desc").value.trim(),
    remote_flag: document.getElementById("m-remote").checked,
    visa_flag: document.getElementById("m-visa").checked,
  };
  if (!payload.title || !payload.company) {
    errEl.textContent = "Please enter both Job Title and Company Name.";
    return;
  }
  const btn = document.getElementById("btn-submit-manual");
  btn.disabled = true;
  try {
    const saved = await api("/api/jobs/manual", { method: "POST", body: JSON.stringify(payload) });
    closeManualModal();
    ["m-title", "m-company", "m-url", "m-desc"].forEach((id) => (document.getElementById(id).value = ""));
    // Always switch to "All" so the newly saved job is visible & open even if it is Check or Blocked.
    state.verdictFilter = "all";
    document.querySelectorAll(".pill").forEach((p) => {
      p.classList.toggle("active", p.dataset.verdict === "all");
    });
    await loadStats();
    await loadJobs();
    if (saved && saved.id) {
      await selectJob(saved.id, true);
    }
  } catch (e) {
    errEl.textContent = `Save failed: ${e.message}`;
  } finally {
    btn.disabled = false;
  }
}

function renderStudioChecklist(containerId, items, selectedIndices, clsName) {
  const wrap = document.getElementById(containerId);
  const selectedSet = new Set(selectedIndices || []);
  if (!items || !items.length) {
    wrap.innerHTML = `<span class="muted small">None listed</span>`;
    return;
  }
  wrap.innerHTML = items.map(
    (item) => `<label class="check chip chip-match" style="cursor:pointer; flex-direction:column; align-items:flex-start; gap:2px;">
      <span><input type="checkbox" class="${clsName}" value="${item.index}" ${selectedSet.has(item.index) ? "checked" : ""} /> ${esc(item.label)}</span>
      ${item.reason ? `<span class="muted" style="font-size:10.5px;">Why: ${esc(item.reason)}</span>` : ""}
    </label>`
  ).join("");
}

function renderSkillLines(skillLines) {
  document.getElementById("studio-skill-lines").innerHTML = (skillLines || [])
    .map((sl, idx) => `<div class="row gap-xs w-full">
      <input class="input input-sm studio-skill-label" data-idx="${idx}" style="width:170px;" value="${esc(sl.label)}" />
      <input class="input input-sm studio-skill-items flex-1" data-idx="${idx}" value="${esc(sl.items)}" />
    </div>`).join("");
}

async function loadTailorDraft() {
  if (!state.activeTailorJob) return;
  const badge = document.getElementById("studio-summary-badge");
  badge.textContent = "Drafting...";
  try {
    const res = await api(`/api/jobs/${state.activeTailorJob.id}/tailor-draft`, {
      method: "POST",
      body: JSON.stringify({
        track_id: document.getElementById("tailor-track").value,
        use_ollama: document.getElementById("tailor-ollama").checked,
      }),
    });
    const d = res.draft;
    document.getElementById("studio-headline").value = d.headline || "";
    document.getElementById("studio-summary").value = d.summary || "";
    badge.textContent = d.summary_used_ollama
      ? "⚠ AI-generated (unverified — check every claim against your profile)"
      : "Deterministic summary (verified facts only)";
    renderStudioChecklist("studio-exp-list", res.options.experience, d.selected_experience, "studio-exp-check");
    renderStudioChecklist("studio-proj-list", res.options.projects, d.selected_projects, "studio-proj-check");
    renderStudioChecklist("studio-cert-list", res.options.certifications, d.selected_certifications, "studio-cert-check");
    renderSkillLines(d.skill_lines || []);
  } catch (e) {
    badge.textContent = `Draft error: ${e.message}`;
  }
}

async function openTailorModal(jobId) {
  const data = await api(`/api/jobs/${jobId}`);
  state.activeTailorJob = data.job;
  document.getElementById("tailor-title").textContent = `Resume Studio: ${data.job.title}`;
  document.getElementById("tailor-subtitle").textContent = `${data.job.company} • ${formatSkillScore(data.job)}`;
  const trackSel = document.getElementById("tailor-track");
  if (data.job.best_track_id) trackSel.value = data.job.best_track_id;
  document.getElementById("studio-fit-breakdown").innerHTML = renderRequirementsBreakdown(data.requirements);

  const missingWrap = document.getElementById("tailor-missing-skills");
  const missing = data.job.missing_skills || [];
  missingWrap.innerHTML = missing.length
    ? missing.map((s) => `<label class="check chip chip-miss" style="cursor:pointer;"><input type="checkbox" class="tailor-skill-check" value="${esc(s)}" /> ${esc(s)}</label>`).join("")
    : `<span class="muted small">No missing catalog skills detected.</span>`;
  document.getElementById("tailor-custom-skills").value = "";
  document.getElementById("prefill-status").textContent = "";
  document.getElementById("tailor-result").classList.add("hidden");
  document.getElementById("tailor-modal").classList.remove("hidden");
  await loadTailorDraft();
}

function closeTailorModal() { document.getElementById("tailor-modal").classList.add("hidden"); }

async function generatePack() {
  if (!state.activeTailorJob) return;
  const btn = document.getElementById("btn-generate-pack");
  btn.disabled = true;
  btn.textContent = "Exporting...";
  try {
    const checkedSkills = Array.from(document.querySelectorAll(".tailor-skill-check:checked")).map((el) => el.value);
    const customSkills = document.getElementById("tailor-custom-skills").value.split(",").map((s) => s.trim()).filter(Boolean);
    const skillLines = Array.from(document.querySelectorAll(".studio-skill-label")).map((lblEl) => {
      const idx = lblEl.dataset.idx;
      const itemsEl = document.querySelector(`.studio-skill-items[data-idx="${idx}"]`);
      return { label: lblEl.value.trim(), items: itemsEl ? itemsEl.value.trim() : "" };
    });
    const res = await api(`/api/jobs/${state.activeTailorJob.id}/tailor`, {
      method: "POST",
      body: JSON.stringify({
        track_id: document.getElementById("tailor-track").value,
        use_ollama: document.getElementById("tailor-ollama").checked,
        extra_skills: [...checkedSkills, ...customSkills],
        persist_extra_skills: document.getElementById("tailor-persist-skills").checked,
        overrides: {
          template: document.getElementById("studio-template").value,
          headline: document.getElementById("studio-headline").value.trim(),
          summary: document.getElementById("studio-summary").value.trim(),
          skill_lines: skillLines,
          selected_experience: Array.from(document.querySelectorAll(".studio-exp-check:checked")).map((el) => parseInt(el.value, 10)),
          selected_projects: Array.from(document.querySelectorAll(".studio-proj-check:checked")).map((el) => parseInt(el.value, 10)),
          selected_certifications: Array.from(document.querySelectorAll(".studio-cert-check:checked")).map((el) => parseInt(el.value, 10)),
        },
      }),
    });
    document.getElementById("tailor-pdf-link").href = res.download_url;
    document.getElementById("tailor-cover-note").value = res.cover_note;
    const badge = document.getElementById("tailor-engine-badge");
    badge.textContent = res.used_ollama ? "PDF + AI note (unverified — review before sending)" : "PDF + deterministic cover note ready";
    badge.className = res.used_ollama ? "badge badge-warn" : "badge badge-good";
    document.getElementById("tailor-result").classList.remove("hidden");
    if (res.saved_to_profile && res.saved_to_profile.length) {
      await loadProfile();
      await loadJobs();
      await loadStats();
    }
  } finally {
    btn.disabled = false;
    btn.textContent = "Export 1-Page PDF + Note";
  }
}

async function triggerPrefill() {
  if (!state.activeTailorJob) return;
  const status = document.getElementById("prefill-status");
  status.textContent = "Launching visible Chromium pre-fill...";
  try {
    const res = await api(`/api/jobs/${state.activeTailorJob.id}/prefill`, { method: "POST" });
    status.textContent = res.message || "Opened — review & submit manually.";
  } catch (e) {
    status.textContent = e.message;
  }
}

function updatePortalLinks() {
  const q = document.getElementById("fetch-query").value.trim() || "fresher";
  const enc = encodeURIComponent(q);
  const slug = q.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "fresher";
  document.getElementById("link-naukri").href = `https://www.naukri.com/${slug}-jobs?experience=0`;
  document.getElementById("link-linkedin").href = `https://www.linkedin.com/jobs/search/?keywords=${enc}&location=India&f_E=1%2C2`;
  document.getElementById("link-internshala").href = `https://internshala.com/jobs/${slug}-jobs/`;
  document.getElementById("link-wellfound").href = `https://wellfound.com/jobs?role=${enc}`;
  document.getElementById("link-unstop").href = `https://unstop.com/jobs?searchTerm=${enc}`;
  document.getElementById("link-indeed").href = `https://in.indeed.com/jobs?q=${enc}&l=India`;
}

document.addEventListener("DOMContentLoaded", async () => {
  initTabs();
  document.getElementById("btn-toggle-fetch").addEventListener("click", () => {
    document.getElementById("fetch-drawer").classList.toggle("hidden");
  });
  document.querySelectorAll(".pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      document.querySelectorAll(".pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      state.verdictFilter = pill.dataset.verdict;
      loadJobs();
    });
  });

  document.getElementById("btn-fetch").addEventListener("click", fetchLiveJobs);
  document.getElementById("btn-open-manual").addEventListener("click", openManualModal);
  document.getElementById("btn-submit-manual").addEventListener("click", submitManualJob);
  document.getElementById("btn-save-profile").addEventListener("click", saveProfile);
  document.getElementById("btn-toggle-json").addEventListener("click", toggleProfileMode);
  document.getElementById("profile-pdf-upload").addEventListener("change", uploadProfilePdf);
  document.getElementById("btn-refresh-gaps").addEventListener("click", loadSkillGaps);
  document.getElementById("gaps-track").addEventListener("change", loadSkillGaps);
  document.getElementById("tracker-status-filter").addEventListener("change", loadTracker);
  document.getElementById("btn-generate-pack").addEventListener("click", generatePack);
  document.getElementById("btn-prefill-apply").addEventListener("click", triggerPrefill);
  document.getElementById("btn-refresh-draft").addEventListener("click", loadTailorDraft);
  document.getElementById("tailor-track").addEventListener("change", loadTailorDraft);
  document.getElementById("btn-copy-cover").addEventListener("click", () => {
    navigator.clipboard.writeText(document.getElementById("tailor-cover-note").value);
  });

  ["filter-q", "filter-eligibility", "filter-seniority", "filter-track"].forEach((id) => {
    document.getElementById(id).addEventListener("input", loadJobs);
    document.getElementById(id).addEventListener("change", loadJobs);
  });
  document.getElementById("fetch-query").addEventListener("input", updatePortalLinks);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeManualModal();
      closeTailorModal();
    }
  });

  updatePortalLinks();
  await loadHealth();
  await loadProfile();
  await loadStats();
  await loadJobs();
});
