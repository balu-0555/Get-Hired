let state = {
  profile: null,
  activeTailorJob: null,
  profileJsonMode: false,
};

const ELIG_BADGE_MAP = {
  india_location: ["India (Location)", "badge-good"],
  india_remote: ["India (Remote)", "badge-good"],
  worldwide_remote: ["Worldwide Remote", "badge-info"],
  visa_sponsorship: ["Visa Sponsorship", "badge-info"],
  region_locked: ["Region-Locked", "badge-bad"],
  language_mismatch: ["Language Mismatch", "badge-bad"],
  clearance_locked: ["Clearance / Citizenship", "badge-bad"],
  off_target_role: ["Off-Target Role", "badge-muted"],
  unclear: ["Verify Location", "badge-warn"],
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
      const m = data.ollama.default_model || "no model pulled";
      badge.textContent = `Ollama: Ready (${m})`;
      badge.className = "badge badge-good";
    } else {
      badge.textContent = "Ollama: Offline (deterministic mode)";
      badge.className = "badge badge-muted";
    }
  } catch {
    badge.textContent = "Server error";
    badge.className = "badge badge-bad";
  }
}

async function loadStats() {
  const s = await api("/api/stats");
  document.getElementById("stat-total").textContent = s.total_jobs;
  document.getElementById("stat-eligible").textContent = s.eligible_jobs;
  document.getElementById("stat-saved").textContent = s.by_status.saved || 0;
  document.getElementById("stat-applied").textContent = s.by_status.applied || 0;
  document.getElementById("stat-interview").textContent = (s.by_status.oa || 0) + (s.by_status.interview || 0);
}

function populateTrackSelects() {
  const tracks = (state.profile && state.profile.role_tracks) || [];
  const ids = ["filter-track", "gaps-track", "tailor-track"];
  ids.forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    const isTailor = id === "tailor-track";
    el.innerHTML = isTailor ? "" : `<option value="">All Role Tracks</option>`;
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
  const skills = p.skills || {};
  grid.innerHTML = Object.entries(skills)
    .map(
      ([k, arr]) => `
        <div class="row wrap gap-sm" style="width:100%;">
          <label class="muted small" style="width:190px; font-weight:600;">${esc(k.replace(/_/g, " "))}</label>
          <input class="input pf-skill-input" data-group="${esc(k)}" style="flex:1; min-width:220px;" value="${esc((arr || []).join(", "))}" />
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
    const grp = el.dataset.group;
    skills[grp] = el.value.split(",").map((s) => s.trim()).filter(Boolean);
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
    btn.textContent = "Switch to Form Editor";
  } else {
    try {
      const parsed = JSON.parse(jsonEl.value);
      state.profile = parsed;
      populateProfileForm(parsed);
    } catch {}
    jsonEl.classList.add("hidden");
    formView.classList.remove("hidden");
    btn.textContent = "Switch to Raw JSON";
  }
}

async function uploadProfilePdf(e) {
  const file = e.target.files && e.target.files[0];
  if (!file) return;
  const status = document.getElementById("profile-status");
  status.textContent = "Extracting contact info & skills from PDF...";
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

    // Merge newly detected skills into confirmed_extra without duplicates
    const existing = new Set(
      Object.values(p.skills || {}).flat().map((s) => String(s).toLowerCase())
    );
    const added = [];
    p.skills = p.skills || {};
    p.skills.confirmed_extra = p.skills.confirmed_extra || [];
    (extracted.skills || []).forEach((s) => {
      if (!existing.has(s.toLowerCase())) {
        p.skills.confirmed_extra.push(s);
        existing.add(s.toLowerCase());
        added.push(s);
      }
    });
    state.profile = p;
    populateProfileForm(p);
    document.getElementById("profile-json").value = JSON.stringify(p, null, 2);
    status.textContent = `Imported PDF (${extracted.page_count} page(s)). Detected ${extracted.skills.length} skills (${added.length} new added). Review and click Save & Re-score Jobs.`;
  } catch (err) {
    status.textContent = `PDF import failed: ${err.message}`;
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
    status.textContent = `Saved! Re-scored ${data.rescored_jobs} jobs against ${data.flat_skills.length} verified skills.`;
    await loadStats();
    await loadJobs();
  } catch (e) {
    status.textContent = `Error: ${e.message}`;
  }
}

function renderJobCard(job) {
  const [eligLabel, eligClass] = ELIG_BADGE_MAP[job.eligibility_tag] || ["Unclear", "badge-muted"];
  const scoreClass = job.match_score >= 65 ? "score-high" : job.match_score < 40 ? "score-low" : "";
  const statusOptions = STATUS_OPTIONS.map(
    (st) => `<option value="${st}" ${job.status === st ? "selected" : ""}>${st.toUpperCase()}</option>`
  ).join("");

  const matchedArr = job.matched_skills || [];
  const missingArr = job.missing_skills || [];
  const totalSkills = matchedArr.length + missingArr.length;
  const matchedChips = matchedArr.map((s) => `<span class="chip chip-match">✓ ${esc(s)}</span>`).join("");
  const missingChips = missingArr.map((s) => `<span class="chip chip-miss">+ ${esc(s)}</span>`).join("");

  const fm = job.fresher_meta || {};
  const metaBadges = [];
  if (fm.passout_years && fm.passout_years.length) metaBadges.push(`<span class="badge badge-info">Batch: ${esc(fm.passout_years.join("/"))}</span>`);
  if (fm.cgpa_cutoff) metaBadges.push(`<span class="badge badge-muted">${esc(fm.cgpa_cutoff)}</span>`);
  if (fm.backlogs) metaBadges.push(`<span class="badge badge-muted">${esc(fm.backlogs)}</span>`);
  if (fm.compensation) metaBadges.push(`<span class="badge badge-good">${esc(fm.compensation)}</span>`);
  if (fm.service_bond) metaBadges.push(`<span class="badge badge-warn" title="${esc(fm.service_bond)}">Bond Mentioned</span>`);
  if (fm.scam_flags && fm.scam_flags.length) {
    const names = fm.scam_flags.map((f) => f.flag).join(", ");
    metaBadges.push(`<span class="badge badge-bad" title="${esc(names)}">⚠ Scam Warning: ${esc(names)}</span>`);
  }

  const evidenceLines = (job.evidence || [])
    .slice(0, 2)
    .map((ev) => {
      const icon = ev.status === "reject" ? "✕" : "✓";
      const clr = ev.status === "reject" ? "#fca5a5" : "#86efac";
      return `<div class="small" style="color:${clr};">${icon} <strong>${esc(ev.rule)}:</strong> ${esc(ev.sentence)}</div>`;
    })
    .join("");

  const yearsTxt = job.years_required !== null && job.years_required !== undefined ? `${job.years_required}+ yrs` : "";
  return `
    <article class="job-card ${job.is_eligible ? "" : "ineligible"}">
      <div class="row-between wrap gap-sm">
        <div>
          <div class="job-title">${esc(job.title)}</div>
          <div class="job-company">${esc(job.company)} <span class="muted">• ${esc(job.location || "Remote")} • ${esc(job.source)}</span></div>
        </div>
        <div class="score-pill ${scoreClass}">${Math.round(job.match_score)}%</div>
      </div>

      <div class="badges">
        <span class="badge ${eligClass}">${eligLabel}</span>
        <span class="badge badge-muted">${esc(job.best_track_name || "General")}</span>
        <span class="badge badge-muted">${esc(job.seniority_tag)} ${yearsTxt ? `(${yearsTxt})` : ""}</span>
        <span class="badge badge-info">${matchedArr.length}/${totalSkills} skills detected</span>
        ${job.salary ? `<span class="badge badge-good">${esc(job.salary)}</span>` : ""}
        ${metaBadges.join("")}
      </div>

      ${evidenceLines ? `<div class="mt-xs">${evidenceLines}</div>` : (job.eligibility_reason ? `<p class="muted small mt-xs">${esc(job.eligibility_reason)}</p>` : "")}

      <div class="skills-row">
        ${matchedChips || ""}
        ${missingChips || ""}
      </div>

      <div class="job-actions">
        <div class="row wrap gap-sm">
          <select class="input" onchange="updateJobStatus(${job.id}, this.value)">${statusOptions}</select>
          <button class="btn btn-primary" onclick='openTailorModal(${job.id})'>Tailor PDF & Note</button>
          <button class="btn btn-secondary" onclick='openJdModal(${job.id})'>View Full JD</button>
          ${job.url ? `<a class="btn btn-secondary" href="${esc(job.url)}" target="_blank" rel="noopener">Open Posting ↗</a>` : ""}
        </div>
        <button class="btn-icon" title="Delete job" onclick="deleteJob(${job.id})">🗑</button>
      </div>
    </article>
  `;
}

async function loadJobs() {
  const params = new URLSearchParams();
  const q = document.getElementById("filter-q").value.trim();
  const elig = document.getElementById("filter-eligibility").value;
  const sen = document.getElementById("filter-seniority").value;
  const track = document.getElementById("filter-track").value;
  const eligOnly = document.getElementById("filter-eligible-only").checked;

  if (q) params.set("q", q);
  if (elig) params.set("eligibility_tag", elig);
  if (sen) params.set("seniority_tag", sen);
  if (track) params.set("track_id", track);
  if (eligOnly) params.set("eligible_only", "true");

  const data = await api(`/api/jobs?${params.toString()}`);
  const container = document.getElementById("jobs-list");
  if (!data.jobs.length) {
    container.innerHTML = `<div class="empty">No matching jobs yet. Click <strong>Fetch Live Jobs</strong> or <strong>+ Paste Job Manually</strong>.</div>`;
    return;
  }
  container.innerHTML = data.jobs.map(renderJobCard).join("");
}

async function loadTracker() {
  const filter = document.getElementById("tracker-status-filter").value;
  const data = await api("/api/jobs?limit=300");
  const tracked = data.jobs.filter((j) =>
    filter ? j.status === filter : !["new", "skipped"].includes(j.status)
  );
  const container = document.getElementById("tracker-list");
  if (!tracked.length) {
    container.innerHTML = `<div class="empty">No tracked applications yet. Mark a job as <strong>SAVED</strong> or <strong>APPLIED</strong> in the Jobs Feed.</div>`;
    return;
  }
  container.innerHTML = tracked.map(renderJobCard).join("");
}

async function loadSkillGaps() {
  const track = document.getElementById("gaps-track").value;
  const params = new URLSearchParams({ eligible_only: "true" });
  if (track) params.set("track_id", track);
  const data = await api(`/api/skill-gaps?${params.toString()}`);
  const container = document.getElementById("gaps-list");
  if (!data.skill_gaps.length) {
    container.innerHTML = `<div class="empty">Fetch or add jobs first to see which missing skills appear most often.</div>`;
    return;
  }
  const rows = data.skill_gaps.map((g) => `
    <div class="gap-row">
      <div>
        <strong>${esc(g.skill)}</strong>
        <div class="muted small">${esc((g.top_tracks || []).join(", "))}</div>
      </div>
      <div class="bar-bg"><div class="bar-fill" style="width: ${Math.min(100, g.percent_of_jobs)}%"></div></div>
      <div class="muted small" style="text-align:right">${g.count}/${data.jobs_analyzed} (${g.percent_of_jobs}%)</div>
    </div>
  `).join("");
  container.innerHTML = `<p class="muted small mb-sm">Analyzed <strong>${data.jobs_analyzed}</strong> eligible jobs.</p>${rows}`;
}

async function fetchLiveJobs() {
  const btn = document.getElementById("btn-fetch");
  const status = document.getElementById("fetch-status");
  const sources = [];
  if (document.getElementById("src-remotive").checked) sources.push("remotive");
  if (document.getElementById("src-arbeitnow").checked) sources.push("arbeitnow");
  if (document.getElementById("src-remoteok").checked) sources.push("remoteok");
  if (document.getElementById("src-jobicy").checked) sources.push("jobicy");
  if (document.getElementById("src-himalayas").checked) sources.push("himalayas");
  if (document.getElementById("src-greenhouse").checked) sources.push("greenhouse");
  if (document.getElementById("src-lever").checked) sources.push("lever");
  if (document.getElementById("src-ashby").checked) sources.push("ashby");
  if (document.getElementById("src-jobspy").checked) sources.push("jobspy");
  const query = document.getElementById("fetch-query").value.trim();

  btn.disabled = true;
  status.textContent = "Fetching live listings from public APIs...";
  try {
    const res = await api("/api/jobs/fetch", {
      method: "POST",
      body: JSON.stringify({ query, sources, limit_per_source: 25 }),
    });
    const details = Object.entries(res.sources)
      .map(([k, v]) => (v.error ? `${k}: error (${v.error})` : `${k}: ${v.fetched}`))
      .join(" | ");
    status.textContent = `Done! Added ${res.summary.inserted} new, updated ${res.summary.updated}. (${details})`;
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
  await loadStats();
  await loadJobs();
}

function openManualModal() { document.getElementById("manual-modal").classList.remove("hidden"); }
function closeManualModal() { document.getElementById("manual-modal").classList.add("hidden"); }

function renderRequirementsBreakdown(reqs) {
  if (!reqs) return "";
  const chip = (arr, cls, prefix) =>
    (arr || []).map((s) => `<span class="chip ${cls}">${prefix} ${esc(s)}</span>`).join("");
  const mustHtml = chip(reqs.must_have_matched, "chip-match", "✓") + chip(reqs.must_have_missing, "chip-miss", "!");
  const niceHtml = chip(reqs.nice_matched, "chip-match", "✓") + chip(reqs.nice_missing, "badge-muted", "+");
  return `
    <div class="small"><strong>Must-Have / Required:</strong> <div class="skills-row mt-xs">${mustHtml || `<span class="muted">None specifically separated</span>`}</div></div>
    <div class="small mt-xs"><strong>Nice-to-Have / Bonus:</strong> <div class="skills-row mt-xs">${niceHtml || `<span class="muted">None listed as optional</span>`}</div></div>
  `;
}

async function openJdModal(jobId) {
  const data = await api(`/api/jobs/${jobId}`);
  const job = data.job;
  document.getElementById("jd-title").textContent = job.title;
  document.getElementById("jd-subtitle").textContent = `${job.company} • ${job.location || "Remote"} • ${job.source}`;
  document.getElementById("jd-skills").innerHTML = renderRequirementsBreakdown(data.requirements);
  document.getElementById("jd-body").textContent = job.description || "(No description stored)";
  document.getElementById("jd-modal").classList.remove("hidden");
}

function closeJdModal() { document.getElementById("jd-modal").classList.add("hidden"); }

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

async function submitManualJob() {
  const payload = {
    title: document.getElementById("m-title").value.trim(),
    company: document.getElementById("m-company").value.trim(),
    location: document.getElementById("m-location").value.trim(),
    url: document.getElementById("m-url").value.trim(),
    description: document.getElementById("m-desc").value.trim(),
    remote_flag: document.getElementById("m-remote").checked,
    visa_flag: document.getElementById("m-visa").checked,
  };
  if (!payload.title || !payload.company) return;
  await api("/api/jobs/manual", { method: "POST", body: JSON.stringify(payload) });
  closeManualModal();
  ["m-title", "m-company", "m-url", "m-desc"].forEach((id) => (document.getElementById(id).value = ""));
  await loadStats();
  await loadJobs();
}

function renderStudioChecklist(containerId, items, selectedIndices, clsName) {
  const wrap = document.getElementById(containerId);
  const selectedSet = new Set(selectedIndices || []);
  if (!items || !items.length) {
    wrap.innerHTML = `<span class="muted small">None listed in profile</span>`;
    return;
  }
  wrap.innerHTML = items
    .map(
      (item) =>
        `<label class="check chip chip-match" style="cursor:pointer;">
          <input type="checkbox" class="${clsName}" value="${item.index}" ${selectedSet.has(item.index) ? "checked" : ""} />
          ${esc(item.label)}
        </label>`
    )
    .join("");
}

function renderSkillLines(skillLines) {
  const wrap = document.getElementById("studio-skill-lines");
  wrap.innerHTML = (skillLines || [])
    .map(
      (sl, idx) =>
        `<div class="row gap-sm" style="width:100%;">
          <input class="input studio-skill-label" data-idx="${idx}" style="width:190px;" value="${esc(sl.label)}" />
          <input class="input studio-skill-items" data-idx="${idx}" style="flex:1;" value="${esc(sl.items)}" />
        </div>`
    )
    .join("");
}

async function loadTailorDraft() {
  if (!state.activeTailorJob) return;
  const badge = document.getElementById("studio-summary-badge");
  badge.textContent = "Drafting role-specific summary & picking relevant items...";
  const btn = document.getElementById("btn-refresh-draft");
  btn.disabled = true;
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
      ? "Drafted by local Ollama (fact-guarded — please review)"
      : "Deterministic draft (review & edit freely)";
    renderStudioChecklist("studio-exp-list", res.options.experience, d.selected_experience, "studio-exp-check");
    renderStudioChecklist("studio-proj-list", res.options.projects, d.selected_projects, "studio-proj-check");
    renderStudioChecklist("studio-cert-list", res.options.certifications, d.selected_certifications, "studio-cert-check");
    renderSkillLines(d.skill_lines || []);
  } catch (e) {
    badge.textContent = `Draft error: ${e.message}`;
  } finally {
    btn.disabled = false;
  }
}

async function openTailorModal(jobId) {
  const data = await api(`/api/jobs/${jobId}`);
  state.activeTailorJob = data.job;
  document.getElementById("tailor-title").textContent = `Resume Studio: ${data.job.title}`;
  document.getElementById("tailor-subtitle").textContent = `${data.job.company} • Match: ${Math.round(data.job.match_score)}% • Matched: ${(data.job.matched_skills || []).join(", ") || "none"}`;
  const trackSel = document.getElementById("tailor-track");
  if (data.job.best_track_id) trackSel.value = data.job.best_track_id;

  const missingWrap = document.getElementById("tailor-missing-skills");
  const missing = data.job.missing_skills || [];
  if (missing.length) {
    missingWrap.innerHTML = missing
      .map(
        (s) =>
          `<label class="check chip chip-miss" style="cursor:pointer;">
            <input type="checkbox" class="tailor-skill-check" value="${esc(s)}" /> ${esc(s)}
          </label>`
      )
      .join("");
  } else {
    missingWrap.innerHTML = `<span class="muted small">No missing catalog skills detected for this JD!</span>`;
  }
  document.getElementById("tailor-custom-skills").value = "";
  document.getElementById("studio-fit-breakdown").innerHTML = renderRequirementsBreakdown(data.requirements);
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
    const customRaw = document.getElementById("tailor-custom-skills").value.trim();
    const customSkills = customRaw
      ? customRaw.split(",").map((s) => s.trim()).filter(Boolean)
      : [];
    const extraSkills = [...checkedSkills, ...customSkills];
    const persistExtra = document.getElementById("tailor-persist-skills").checked;

    const skillLines = Array.from(document.querySelectorAll(".studio-skill-label")).map((lblEl) => {
      const idx = lblEl.dataset.idx;
      const itemsEl = document.querySelector(`.studio-skill-items[data-idx="${idx}"]`);
      return { label: lblEl.value.trim(), items: itemsEl ? itemsEl.value.trim() : "" };
    });

    const overrides = {
      template: document.getElementById("studio-template").value,
      headline: document.getElementById("studio-headline").value.trim(),
      summary: document.getElementById("studio-summary").value.trim(),
      skill_lines: skillLines,
      selected_experience: Array.from(document.querySelectorAll(".studio-exp-check:checked")).map((el) => parseInt(el.value, 10)),
      selected_projects: Array.from(document.querySelectorAll(".studio-proj-check:checked")).map((el) => parseInt(el.value, 10)),
      selected_certifications: Array.from(document.querySelectorAll(".studio-cert-check:checked")).map((el) => parseInt(el.value, 10)),
    };

    const res = await api(`/api/jobs/${state.activeTailorJob.id}/tailor`, {
      method: "POST",
      body: JSON.stringify({
        track_id: document.getElementById("tailor-track").value,
        use_ollama: document.getElementById("tailor-ollama").checked,
        extra_skills: extraSkills,
        persist_extra_skills: persistExtra,
        overrides,
      }),
    });
    document.getElementById("tailor-pdf-link").href = res.download_url;
    document.getElementById("tailor-cover-note").value = res.cover_note;
    const badge = document.getElementById("tailor-engine-badge");
    const savedNote = res.saved_to_profile && res.saved_to_profile.length
      ? ` • Saved to profile: ${res.saved_to_profile.join(", ")}`
      : "";
    badge.textContent =
      (res.used_ollama ? "Exported + cover note by local Ollama" : "Exported + deterministic cover note") +
      savedNote;
    badge.className = res.used_ollama ? "badge badge-good" : "badge badge-info";
    document.getElementById("tailor-result").classList.remove("hidden");

    if (res.saved_to_profile && res.saved_to_profile.length) {
      await loadProfile();
      await loadJobs();
      await loadStats();
    }
  } finally {
    btn.disabled = false;
    btn.textContent = "Export Tailored 1-Page PDF + Cover Note";
  }
}

async function triggerPrefill() {
  if (!state.activeTailorJob) return;
  const status = document.getElementById("prefill-status");
  status.textContent = "Launching visible Chromium pre-fill window...";
  try {
    const res = await api(`/api/jobs/${state.activeTailorJob.id}/prefill`, { method: "POST" });
    status.textContent = res.message || "Browser opened — review & submit manually.";
  } catch (e) {
    status.textContent = e.message;
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  initTabs();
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

  ["filter-q", "filter-eligibility", "filter-seniority", "filter-track", "filter-eligible-only"].forEach((id) => {
    document.getElementById(id).addEventListener("input", loadJobs);
    document.getElementById(id).addEventListener("change", loadJobs);
  });
  document.getElementById("fetch-query").addEventListener("input", updatePortalLinks);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeManualModal();
      closeJdModal();
      closeTailorModal();
    }
  });
  updatePortalLinks();

  await loadHealth();
  await loadProfile();
  await loadStats();
  await loadJobs();
});
