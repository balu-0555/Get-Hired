let state = {
  profile: null,
  activeTailorJob: null,
  profileJsonMode: false,
  verdictFilter: "apply", // apply | check | blocked
  whereFilters: ["Hyderabad", "Bengaluru", "Remote"],
  jobs: [],
  selectedJobId: null,
  lastVisitIso: null,
  bulletRewrites: [],
  bulletOverrides: {},
  skillCategories: [], // [{key, label, items}]
  profileProjects: [], // editable project objects
  githubDrafts: [],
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

/* ---------- Theme Switch (persisted in localStorage) ---------- */
function applyTheme(theme) {
  const t = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", t);
  try { localStorage.setItem("gethired_theme", t); } catch {}
  document.querySelectorAll(".theme-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.setTheme === t);
  });
}

function initTheme() {
  let saved = "light";
  try {
    const raw = localStorage.getItem("gethired_theme");
    if (raw === "dark" || raw === "light") saved = raw;
  } catch {}
  applyTheme(saved);
  document.querySelectorAll(".theme-btn").forEach((btn) => {
    btn.addEventListener("click", () => applyTheme(btn.dataset.setTheme));
  });
}

/* ---------- Helpers ---------- */
function verdictOf(job) {
  const key = job.verdict || (!job.is_eligible ? "blocked" : (job.eligibility_tag === "unclear" || job.match_score < 45 ? "check" : "apply"));
  const cls = key === "blocked" ? "pill-bad" : (key === "check" ? "pill-warn" : "pill-good");
  const label = job.verdict_label || (key === "blocked" ? "Blocked" : (key === "check" ? "Check" : "Apply"));
  return { key, label, cls, reason: job.verdict_reason || job.eligibility_reason || "" };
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

function skillRatioLabel(job) {
  const matched = (job.matched_skills || []).length;
  const total = matched + (job.missing_skills || []).length;
  if (total === 0) return "no skills listed";
  return `${matched} of ${total} skills`;
}

const LOCATION_OPTIONS = [
  "Remote",
  "Hyderabad", "Bengaluru", "Chennai", "Pune", "Mumbai", "Navi Mumbai",
  "Noida", "Gurugram", "Delhi", "Kolkata", "Ahmedabad", "Kochi",
  "Coimbatore", "Jaipur", "Indore", "Chandigarh", "Thiruvananthapuram",
  "Visakhapatnam", "Nagpur", "Mysuru", "Surat",
  "Telangana", "Karnataka", "Maharashtra", "Tamil Nadu",
  "Andhra Pradesh", "Kerala", "Gujarat", "Rajasthan", "Uttar Pradesh",
  "Haryana", "West Bengal", "Madhya Pradesh", "Punjab", "India",
];

function cleanEvidence(s) {
  return String(s || "").replace(/\*\*/g, "").replace(/^(?:[\*\•\-–—]\s+)+/, "").replace(/\s+/g, " ").trim();
}

function shortReason(job, v) {
  if (v.key === "apply") return `Eligible · ${skillRatioLabel(job)}`;
  const r = String(v.reason || "");
  if (/registration fee/i.test(r)) return `${v.label} · registration fee`;
  if (/security deposit/i.test(r)) return `${v.label} · security deposit`;
  if (/pay for training/i.test(r)) return `${v.label} · pay for training`;
  if (/upfront payment/i.test(r)) return `${v.label} · upfront payment`;
  if (/free-mail contact/i.test(r)) return `${v.label} · free-mail contact`;
  if (/whatsapp\/telegram/i.test(r)) return `${v.label} · WhatsApp/Telegram`;
  if (/unrealistic pay/i.test(r)) return `${v.label} · unrealistic pay`;
  if (/missing company site/i.test(r)) return `${v.label} · missing site`;
  if (/scam warning:/i.test(r)) {
    const flagPart = r.replace(/^.*scam warning:\s*/i, "").split(",")[0].trim();
    return `${v.label} · ${flagPart.toLowerCase()}`;
  }
  if (/verify listing:/i.test(r)) {
    const flagPart = r.replace(/^.*verify listing:\s*/i, "").split(",")[0].trim();
    return `${v.label} · ${flagPart.toLowerCase()}`;
  }
  if (/no visa|unable to.*sponsor|sponsorship.*not/i.test(r)) return `${v.label} · no visa sponsorship`;
  if (/master'?s|phd/i.test(r)) return `${v.label} · requires Master's`;
  if (/institute|iit/i.test(r)) return `${v.label} · institute limit`;
  if (/clearance|poly/i.test(r)) return `${v.label} · clearance required`;
  if (/language|burmese|french|german|spanish|tamil/i.test(r)) return `${v.label} · language mismatch`;
  if (/requires\s+\d+\+/i.test(r)) return `${v.label} · experience limit`;
  if (/fresher.*apply|mixed seniority/i.test(r)) return `${v.label} · mixed experience`;
  if (/extensive experience/i.test(r)) return `${v.label} · extensive experience`;
  if (/region|tied to|on-site/i.test(r)) return `${v.label} · region-locked`;
  if (/low skill match/i.test(r)) return `${v.label} · ${skillRatioLabel(job)}`;
  return v.label;
}

const STATE_ALIASES = {
  hyderabad: ["hyderabad", "ts, india", "telangana"],
  bengaluru: ["bengaluru", "bangalore", "ka, india", "karnataka"],
  chennai: ["chennai", "tn, india", "tamil nadu"],
  pune: ["pune", "mh, india"],
  mumbai: ["mumbai", "navi mumbai", "thane", "mh, india"],
  noida: ["noida", "up, india"],
  gurugram: ["gurugram", "gurgaon", "hr, india", "haryana"],
  delhi: ["delhi", "new delhi", "dl, india", "ncr"],
  kolkata: ["kolkata", "wb, india", "west bengal"],
  telangana: ["telangana", "ts, india", "hyderabad"],
  karnataka: ["karnataka", "ka, india", "bengaluru", "bangalore", "mysuru"],
  maharashtra: ["maharashtra", "mh, india", "pune", "mumbai", "nagpur"],
  "tamil nadu": ["tamil nadu", "tn, india", "chennai", "coimbatore"],
  "andhra pradesh": ["andhra pradesh", "ap, india", "visakhapatnam", "vizag"],
  kerala: ["kerala", "kl, india", "kochi", "trivandrum", "thiruvananthapuram"],
  gujarat: ["gujarat", "gj, india", "ahmedabad", "surat"],
  india: ["india"],
};

function matchesWhereFilter(job) {
  if (!state.whereFilters.length) return true;
  const hay = `${job.location || ""} ${job.eligibility_tag || ""} ${job.remote_flag ? "remote" : ""}`.toLowerCase();
  return state.whereFilters.some((w) => {
    const wl = w.toLowerCase();
    if (wl === "remote") return hay.includes("remote") || hay.includes("worldwide");
    const aliases = STATE_ALIASES[wl];
    if (aliases) return aliases.some((a) => hay.includes(a));
    return hay.includes(wl);
  });
}

function renderLocationPicker() {
  const optsEl = document.getElementById("loc-options");
  if (!optsEl) return;
  const term = (document.getElementById("loc-search")?.value || "").trim().toLowerCase();
  const selectedLow = new Set(state.whereFilters.map((w) => w.toLowerCase()));
  const filtered = LOCATION_OPTIONS.filter((opt) => !term || opt.toLowerCase().includes(term));
  optsEl.innerHTML = filtered.map((opt) => {
    const checked = selectedLow.has(opt.toLowerCase()) ? "checked" : "";
    return `<label class="check small"><input type="checkbox" class="loc-opt-cb" value="${esc(opt)}" ${checked} /> ${esc(opt)}</label>`;
  }).join("");
  optsEl.querySelectorAll(".loc-opt-cb").forEach((cb) => {
    cb.addEventListener("change", () => {
      const val = cb.value;
      if (cb.checked) {
        if (!state.whereFilters.some((w) => w.toLowerCase() === val.toLowerCase())) {
          state.whereFilters.push(val);
        }
      } else {
        state.whereFilters = state.whereFilters.filter((w) => w.toLowerCase() !== val.toLowerCase());
      }
      renderWhereChips();
      loadJobs();
    });
  });
}

function clearWhereFilters() {
  state.whereFilters = [];
  renderWhereChips();
  renderLocationPicker();
  loadJobs();
}

function renderWhereChips() {
  const wrap = document.getElementById("where-chips");
  wrap.innerHTML = state.whereFilters
    .map((w, i) => `<button type="button" class="where-chip" data-remove-where="${i}">${esc(w)} ×</button>`)
    .join("");
  wrap.querySelectorAll("[data-remove-where]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = parseInt(btn.dataset.removeWhere, 10);
      state.whereFilters.splice(idx, 1);
      renderWhereChips();
      loadJobs();
    });
  });
}

/* ---------- Navigation & Health ---------- */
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

async function loadStats() {
  const s = await api("/api/stats");
  const vc = s.verdict_counts || { apply: 0, check: 0, blocked: 0 };
  const tracked = (s.by_status.saved || 0) + (s.by_status.applied || 0) + (s.by_status.oa || 0)
    + (s.by_status.interview || 0) + (s.by_status.offer || 0) + (s.by_status.rejected || 0);
  document.getElementById("nav-elig-count").textContent = vc.apply || 0;
  document.getElementById("nav-tracked-count").textContent = tracked;
  document.getElementById("count-apply").textContent = vc.apply || 0;
  document.getElementById("count-check").textContent = vc.check || 0;
  document.getElementById("count-blocked").textContent = vc.blocked || 0;
}

function populateTrackSelects() {
  const tracks = (state.profile && state.profile.role_tracks) || [];
  ["gaps-track", "tailor-track"].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    const isTailor = id === "tailor-track";
    el.innerHTML = isTailor ? "" : `<option value="">All tracks</option>`;
    tracks.forEach((t) => {
      const opt = document.createElement("option");
      opt.value = t.id;
      opt.textContent = t.name;
      el.appendChild(opt);
    });
  });
}

function formatCategoryLabel(rawKey) {
  const s = String(rawKey || "").replace(/_/g, " ").trim();
  if (!s) return "";
  return s.split(/\s+/).map((w) => {
    const wl = w.toLowerCase();
    if (["qa", "ai", "ml", "ui", "ux", "sql", "api", "apis", "crm", "seo", "erp", "aws", "gcp", "ci/cd"].includes(wl)) {
      return wl.toUpperCase();
    }
    if (wl === "and") return "&";
    return w.charAt(0).toUpperCase() + w.slice(1);
  }).join(" ");
}

function renderProfileSkillCategories() {
  const grid = document.getElementById("pf-skills-grid");
  if (!grid) return;
  if (!state.skillCategories.length) {
    grid.innerHTML = `<div class="muted small">No skill categories yet. Click <strong>+ Add category</strong> to add your own heading (e.g. Sales &amp; CRM, Languages, Design Tools).</div>`;
    return;
  }
  grid.innerHTML = state.skillCategories.map((cat, idx) => `
    <div class="row wrap gap-xs w-full" style="align-items:center;">
      <input class="input pf-cat-label" data-idx="${idx}" style="width:200px; font-weight:600;" value="${esc(cat.label)}" placeholder="Heading (e.g. Sales &amp; CRM)" />
      <input class="input pf-cat-items flex-1" data-idx="${idx}" value="${esc(cat.items)}" placeholder="Skills (comma-separated)" />
      <button type="button" class="btn btn-outline btn-xs" title="Move up" onclick="moveSkillCat(${idx}, -1)" ${idx === 0 ? "disabled" : ""}>↑</button>
      <button type="button" class="btn btn-outline btn-xs" title="Move down" onclick="moveSkillCat(${idx}, 1)" ${idx === state.skillCategories.length - 1 ? "disabled" : ""}>↓</button>
      <button type="button" class="btn btn-outline btn-xs" title="Delete category" onclick="removeSkillCat(${idx})">✕</button>
    </div>
  `).join("");
}

function syncSkillCatsFromDom() {
  document.querySelectorAll(".pf-cat-label").forEach((lblEl) => {
    const idx = parseInt(lblEl.dataset.idx, 10);
    const itemsEl = document.querySelector(`.pf-cat-items[data-idx="${idx}"]`);
    if (state.skillCategories[idx]) {
      state.skillCategories[idx].label = lblEl.value;
      state.skillCategories[idx].items = itemsEl ? itemsEl.value : "";
    }
  });
}

function addSkillCat() {
  syncSkillCatsFromDom();
  state.skillCategories.push({ label: "", items: "" });
  renderProfileSkillCategories();
  const inputs = document.querySelectorAll(".pf-cat-label");
  if (inputs.length) inputs[inputs.length - 1].focus();
}

function removeSkillCat(idx) {
  syncSkillCatsFromDom();
  state.skillCategories.splice(idx, 1);
  renderProfileSkillCategories();
}

function moveSkillCat(idx, dir) {
  syncSkillCatsFromDom();
  const target = idx + dir;
  if (target < 0 || target >= state.skillCategories.length) return;
  const tmp = state.skillCategories[idx];
  state.skillCategories[idx] = state.skillCategories[target];
  state.skillCategories[target] = tmp;
  renderProfileSkillCategories();
}

function renderProfileProjects() {
  const grid = document.getElementById("pf-projects-grid");
  if (!grid) return;
  if (!state.profileProjects.length) {
    grid.innerHTML = `<div class="muted small">No projects yet. Add one manually or click <strong>Import from GitHub</strong>.</div>`;
    return;
  }
  grid.innerHTML = state.profileProjects.map((proj, idx) => {
    const techStr = (proj.tech || []).join(", ");
    const bulletsStr = (proj.bullets || []).map((b) => (typeof b === "object" ? b.text : b)).filter(Boolean).join("\n");
    return `
      <div class="subcard" style="padding:10px;">
        <div class="row wrap gap-xs" style="align-items:center;">
          <input class="input pf-proj-name flex-1" data-idx="${idx}" value="${esc(proj.name || "")}" placeholder="Project name" />
          <input class="input pf-proj-link flex-1" data-idx="${idx}" value="${esc(proj.link || "")}" placeholder="https://github.com/user/repo" />
          <button type="button" class="btn btn-outline btn-xs" onclick="removeProfileProject(${idx})">Delete</button>
        </div>
        <input class="input pf-proj-tech w-full mt-xs" data-idx="${idx}" value="${esc(techStr)}" placeholder="Tech / tools (comma-separated)" />
        <textarea class="input pf-proj-bullets w-full mt-xs" data-idx="${idx}" rows="2" placeholder="One bullet per line (action + what it does)">${esc(bulletsStr)}</textarea>
      </div>`;
  }).join("");
}

function syncProjectsFromDom() {
  document.querySelectorAll(".pf-proj-name").forEach((el) => {
    const idx = parseInt(el.dataset.idx, 10);
    if (!state.profileProjects[idx]) return;
    const linkEl = document.querySelector(`.pf-proj-link[data-idx="${idx}"]`);
    const techEl = document.querySelector(`.pf-proj-tech[data-idx="${idx}"]`);
    const bulEl = document.querySelector(`.pf-proj-bullets[data-idx="${idx}"]`);
    state.profileProjects[idx] = {
      ...state.profileProjects[idx],
      name: el.value.trim(),
      link: linkEl ? linkEl.value.trim() : "",
      tech: techEl ? techEl.value.split(",").map((s) => s.trim()).filter(Boolean) : [],
      bullets: bulEl ? bulEl.value.split("\n").map((s) => s.trim()).filter(Boolean) : [],
    };
  });
}

function addProfileProject() {
  syncProjectsFromDom();
  state.profileProjects.unshift({ name: "", link: "", tech: [], tracks: [], bullets: [] });
  renderProfileProjects();
}

function removeProfileProject(idx) {
  syncProjectsFromDom();
  state.profileProjects.splice(idx, 1);
  renderProfileProjects();
}

async function importGithubToReview() {
  const input = document.getElementById("pf-github-import-url");
  const status = document.getElementById("pf-github-status");
  const review = document.getElementById("pf-github-review");
  const urlOrUser = (input?.value || "").trim();
  if (!urlOrUser) {
    status.textContent = "Enter a GitHub username or repo URL first.";
    return;
  }
  status.textContent = "Fetching public repositories from GitHub...";
  review.classList.add("hidden");
  try {
    const data = await api("/api/profile/import-github", {
      method: "POST",
      body: JSON.stringify({ url_or_user: urlOrUser, limit: 8 }),
    });
    state.githubDrafts = data.projects || [];
    if (!state.githubDrafts.length) {
      status.textContent = `No public non-fork repositories found for ${data.owner}.`;
      return;
    }
    status.textContent = `Found ${state.githubDrafts.length} repo(s) for ${data.owner}. Select the ones to add, then review and save.`;
    review.innerHTML = state.githubDrafts.map((p, i) => `
      <label class="subcard check" style="padding:8px; align-items:flex-start; gap:8px; cursor:pointer;">
        <input type="checkbox" class="gh-draft-cb" value="${i}" checked style="margin-top:3px;" />
        <div>
          <strong class="small">${esc(p.name)}</strong>
          ${p.tech && p.tech.length ? `<span class="muted small"> · ${esc(p.tech.join(", "))}</span>` : ""}
          <div class="muted small">${esc((p.bullets || [])[0] || "")}</div>
        </div>
      </label>
    `).join("") + `
      <div class="row-end gap-xs mt-xs">
        <button type="button" class="btn btn-outline btn-xs" onclick="document.getElementById('pf-github-review').classList.add('hidden')">Cancel</button>
        <button type="button" class="btn btn-primary btn-xs" onclick="applySelectedGithubProjects()">Add selected to form</button>
      </div>`;
    review.classList.remove("hidden");
  } catch (e) {
    status.textContent = `GitHub import failed: ${e.message}`;
  }
}

function applySelectedGithubProjects() {
  syncProjectsFromDom();
  const existingNames = new Set(state.profileProjects.map((p) => String(p.name || "").toLowerCase()));
  let added = 0;
  document.querySelectorAll(".gh-draft-cb:checked").forEach((cb) => {
    const draft = state.githubDrafts[parseInt(cb.value, 10)];
    if (!draft) return;
    if (!existingNames.has(draft.name.toLowerCase())) {
      state.profileProjects.push({
        name: draft.name,
        link: draft.link,
        tech: draft.tech || [],
        tracks: [],
        bullets: draft.bullets || [],
      });
      existingNames.add(draft.name.toLowerCase());
      added++;
    }
  });
  document.getElementById("pf-github-review").classList.add("hidden");
  document.getElementById("pf-github-status").textContent = `Added ${added} project(s) to the form below. Edit any wording and click Save and re-score.`;
  renderProfileProjects();
}

/* ---------- Profile Form ---------- */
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
  document.getElementById("pf-core-skills").value = (p.core_skills || []).join(", ");
  document.getElementById("pf-never-skills").value = (p.never_on_resumes || []).join(", ");
  document.getElementById("pf-india-remote").checked = pref.include_india_remote !== false;
  document.getElementById("pf-world-remote").checked = pref.include_worldwide_remote !== false;
  document.getElementById("pf-visa").checked = pref.include_visa_sponsorship !== false;

  // Hide empty default headings; show only user's populated categories in clean Title Case
  state.skillCategories = Object.entries(p.skills || {})
    .filter(([, arr]) => Array.isArray(arr) && arr.length > 0)
    .map(([k, arr]) => ({ label: formatCategoryLabel(k), items: arr.join(", ") }));
  renderProfileSkillCategories();

  state.profileProjects = JSON.parse(JSON.stringify(p.projects || []));
  renderProfileProjects();
}

function readProfileFromForm() {
  syncSkillCatsFromDom();
  syncProjectsFromDom();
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
  base.core_skills = splitList("pf-core-skills");
  base.never_on_resumes = splitList("pf-never-skills");
  const skills = {};
  state.skillCategories.forEach((cat) => {
    const label = String(cat.label || "").trim();
    const items = String(cat.items || "").split(",").map((s) => s.trim()).filter(Boolean);
    if (label && items.length) {
      skills[label] = items;
    }
  });
  base.skills = skills;
  base.projects = state.profileProjects.filter((pr) => String(pr.name || "").trim());
  return base;
}

function setProfileMode(jsonMode) {
  state.profileJsonMode = jsonMode;
  const formView = document.getElementById("profile-form-view");
  const jsonEl = document.getElementById("profile-json");
  const btnForm = document.getElementById("btn-mode-form");
  const btnJson = document.getElementById("btn-toggle-json");
  if (jsonMode) {
    jsonEl.value = JSON.stringify(readProfileFromForm(), null, 2);
    formView.classList.add("hidden");
    jsonEl.classList.remove("hidden");
    btnForm.className = "btn btn-outline";
    btnJson.className = "btn btn-primary";
  } else {
    try {
      const parsed = JSON.parse(jsonEl.value);
      state.profile = parsed;
      populateProfileForm(parsed);
    } catch {}
    jsonEl.classList.add("hidden");
    formView.classList.remove("hidden");
    btnForm.className = "btn btn-primary";
    btnJson.className = "btn btn-outline";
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
    status.textContent = `Imported ${extracted.skills.length} skills (${added} new). Review & click Save and re-score.`;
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

let rescorePollTimer = null;

async function pollRescoreStatus() {
  const wrap = document.getElementById("rescore-progress-wrap");
  const textEl = document.getElementById("rescore-progress-text");
  const pctEl = document.getElementById("rescore-progress-pct");
  const barEl = document.getElementById("rescore-progress-bar");
  const status = document.getElementById("profile-status");
  if (!wrap) return;
  wrap.classList.remove("hidden");
  try {
    const st = await api("/api/rescore/status");
    const pct = st.percent ?? 0;
    if (barEl) barEl.style.width = `${pct}%`;
    if (pctEl) pctEl.textContent = `${pct}%`;
    if (st.running) {
      if (textEl) textEl.textContent = `Re-scoring ${st.done} / ${st.total || "?"} jobs (${st.skipped || 0} unchanged skipped)...`;
      rescorePollTimer = setTimeout(pollRescoreStatus, 400);
    } else if (st.error) {
      if (textEl) textEl.textContent = `Re-score failed: ${st.error}`;
    } else {
      if (textEl) textEl.textContent = `Re-scored ${st.done} jobs (${st.skipped || 0} skipped) in ${st.elapsed_ms || 0} ms`;
      if (status) status.textContent = `Saved! Re-scored ${st.done} jobs (${st.skipped || 0} skipped, ${st.elapsed_ms || 0} ms).`;
      await loadStats();
      await loadJobs();
    }
  } catch (e) {
    if (textEl) textEl.textContent = `Status error: ${e.message}`;
  }
}

async function saveProfile() {
  const status = document.getElementById("profile-status");
  if (rescorePollTimer) { clearTimeout(rescorePollTimer); rescorePollTimer = null; }
  try {
    const parsed = state.profileJsonMode
      ? JSON.parse(document.getElementById("profile-json").value)
      : readProfileFromForm();
    const data = await api("/api/profile", { method: "PUT", body: JSON.stringify(parsed) });
    state.profile = data.profile;
    document.getElementById("profile-json").value = JSON.stringify(data.profile, null, 2);
    populateProfileForm(data.profile);
    populateTrackSelects();
    status.textContent = `Saved in ${data.timing_ms || 0} ms. Re-scoring jobs in background...`;
    pollRescoreStatus();
  } catch (e) {
    status.textContent = `Error: ${e.message}`;
  }
}

/* ---------- Jobs List & Detail ---------- */
function renderJobCard(job) {
  const v = verdictOf(job);
  const fm = job.fresher_meta || {};
  const payText = formatPayOnce(job.salary, fm.compensation);
  const selected = state.selectedJobId === job.id ? "selected" : "";
  const metaParts = [job.company, job.location || "Remote"];
  if (payText) metaParts.push(payText);
  if (job.age_label) metaParts.push(job.age_label);
  const isNew = state.lastVisitIso && job.created_at && job.created_at > state.lastVisitIso;
  const newTag = isNew ? `<span class="pill-badge pill-good" style="margin-left:6px;">New</span>` : "";
  return `
    <div class="job-card-row ${selected}" onclick="selectJob(${job.id})">
      <div class="job-card-title">${esc(job.title)}${newTag}</div>
      <div class="job-card-meta">${esc(metaParts.join(" · "))}</div>
      <span class="pill-badge ${v.cls}">${esc(shortReason(job, v))}</span>
    </div>
  `;
}

function renderStructuredJD(rawText) {
  let text = String(rawText || "").trim();
  if (!text) return `<p class="jd-para muted">(No description stored)</p>`;

  // Split inline **Heading:** markers and inline "* " bullets onto separate lines
  const headingWords = [
    "About the Role", "About the Job", "About Us", "Job Description",
    "Position Details", "Responsibilities and Duties", "Responsibilities",
    "Required Skills", "Requirements", "Qualifications and Skills",
    "Qualifications", "Minimum Qualifications", "Eligibility",
    "Who Can Apply", "What You'll Do", "What You Will Learn",
    "What You'll Gain", "What We Offer", "Nice-to-have", "Nice to Have",
    "Preferred Skills", "Benefits", "How to Apply", "Skills Required",
    "Experience", "Location", "Stipend", "Salary", "Note",
  ];
  const headAlt = headingWords.map((h) => h.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|");
  text = text.replace(new RegExp(`\\s*\\*\\*(${headAlt}):?\\*\\*:?\\s*`, "gi"), "\n\n## $1\n");
  text = text.replace(new RegExp(`(^|\\n)(${headAlt}):\\s*`, "gi"), "\n\n## $2\n");
  text = text.replace(/\s+\*\s+/g, "\n• ");
  text = text.replace(/\s+•\s+/g, "\n• ");
  text = text.replace(/\*\*/g, "");

  const lines = text.split("\n").map((ln) => ln.trim());
  const parts = [];
  let inList = false;
  const closeList = () => { if (inList) { parts.push("</ul>"); inList = false; } };

  for (const ln of lines) {
    if (!ln) { closeList(); continue; }
    if (ln.startsWith("## ")) {
      closeList();
      parts.push(`<h4 class="jd-heading">${esc(ln.slice(3))}</h4>`);
    } else if (/^[•\-]\s+/.test(ln)) {
      if (!inList) { parts.push(`<ul class="jd-list">`); inList = true; }
      parts.push(`<li>${esc(ln.replace(/^[•\-]\s+/, ""))}</li>`);
    } else {
      closeList();
      parts.push(`<p class="jd-para">${esc(ln)}</p>`);
    }
  }
  closeList();
  return parts.join("");
}

function relevantProjectsForJob(job) {
  const projs = (state.profile && state.profile.projects) || [];
  const matchedLow = new Set((job.matched_skills || []).map((s) => s.toLowerCase()));
  const trackId = job.best_track_id || "";
  const scored = projs.map((p) => {
    const tech = (p.tech || []).map((t) => String(t));
    const overlap = tech.filter((t) => matchedLow.has(t.toLowerCase()));
    const inTrack = trackId && (p.tracks || []).includes(trackId) ? 1 : 0;
    const score = inTrack * 2 + overlap.length;
    const note = overlap.length ? `${overlap.slice(0, 3).join(", ")} match this job` : (inTrack ? "matches target role track" : "");
    return { p, score, note };
  }).filter((x) => x.score > 0);
  scored.sort((a, b) => b.score - a.score);
  return scored.slice(0, 2);
}

async function selectJob(jobId, openMobile = true) {
  state.selectedJobId = jobId;
  const data = await api(`/api/jobs/${jobId}`);
  const job = data.job;
  const v = verdictOf(job);
  const fm = data.fresher_meta || {};
  const payText = formatPayOnce(job.salary, fm.compensation);

  const heading = v.key === "apply" ? "Why you can apply" : (v.key === "check" ? "Why to check" : "Why this is blocked");
  const rows = [];
  rows.push({
    label: "Location",
    val: `${esc(job.location || "Remote")} · <span class="reason-quote">${esc(job.eligibility_reason || v.reason)}</span>`,
  });
  const expText = job.seniority_tag + (job.years_required !== null ? ` (${job.years_required}+ yrs)` : "");
  const expEv = (data.evidence || []).find((e) => e.rule === "seniority" || e.rule === "degree" || e.rule === "institute");
  rows.push({
    label: "Experience",
    val: `${esc(expText)}${expEv ? ` · <span class="reason-quote">"${esc(expEv.sentence)}"</span>` : ""}`,
  });
  if (payText) {
    rows.push({ label: "Pay", val: esc(payText) });
  }
  if (fm.cgpa_cutoff) rows.push({ label: "Marks", val: esc(fm.cgpa_cutoff) });
  if (fm.service_bond) rows.push({ label: "Bond", val: esc(cleanEvidence(fm.service_bond)) });
  if (fm.scam_flags && fm.scam_flags.length) {
    const scamHtml = fm.scam_flags
      .map((f) => {
        const sent = cleanEvidence(f.sentence || f.snippet || "");
        return `<div><span class="error-text">${esc(f.flag)}</span>${sent ? ` · <span class="reason-quote">"${esc(sent)}"</span>` : ""}</div>`;
      })
      .join("");
    rows.push({ label: "Scam flag", val: scamHtml });
  }

  const projs = relevantProjectsForJob(job);
  const projHtml = projs.length
    ? projs.map((x) => `<div class="proj-item"><strong>${esc(x.p.name.split("–")[0].trim())}</strong> <span>· ${esc(x.note)}</span></div>`).join("")
    : `<div class="muted small">No direct project overlap detected.</div>`;

  const matched = job.matched_skills || [];
  const missing = job.missing_skills || [];
  const haveChips = matched.map((s) => `<span class="skill-chip skill-have">${esc(s)}</span>`).join("");
  const missChips = missing.map((s) => `<span class="skill-chip skill-miss">${esc(s)}</span>`).join("");

  const checklist = data.fresher_checklist || [];
  const checklistIcon = (st) => st === "pass" ? "✓" : (st === "fail" ? "✕" : (st === "warn" ? "⚠" : "·"));
  const checklistCls = (st) => st === "pass" ? "pill-good" : (st === "fail" ? "pill-bad" : (st === "warn" ? "pill-warn" : ""));
  const checklistHtml = checklist.length
    ? checklist.map((c) => {
      const displayVal = c.key === "stipend" && c.status === "pass" ? (formatPayOnce(c.jd_value, "") || c.jd_value) : c.jd_value;
      const cleanEv = cleanEvidence(c.evidence || "");
      return `
      <div class="reason-row">
        <strong>${esc(c.label)}</strong>
        <div>
          <span class="pill-badge ${checklistCls(c.status)}" style="margin-right:6px;">${checklistIcon(c.status)} ${esc(displayVal)}</span>
          <span class="small muted">${esc(c.comparison)}${c.profile_value && c.profile_value !== "—" && c.profile_value !== "Listed" ? ` (you: ${esc(c.profile_value)})` : ""}</span>
          ${cleanEv ? `<div class="reason-quote small" style="margin-top:2px;">"${esc(cleanEv)}"</div>` : ""}
        </div>
      </div>`;
    }).join("")
    : "";

  const isApplied = job.status === "applied";
  const detailEl = document.getElementById("job-detail");
  detailEl.innerHTML = `
    <button class="btn btn-outline mobile-back" onclick="closeMobileDetail()">← Back to jobs</button>
    <div class="detail-header">
      <div>
        <h2 class="detail-title">${esc(job.title)}</h2>
        <div class="detail-meta">${esc(job.company)} · ${esc(job.location || "Remote")} · ${esc(job.source)}</div>
      </div>
      <div class="detail-actions">
        ${job.url ? `<a class="btn btn-outline" href="${esc(job.url)}" target="_blank" rel="noopener">Open posting</a>` : ""}
        <button class="btn btn-outline" onclick="markApplied(${job.id})">${isApplied ? "Applied ✓" : "Mark applied"}</button>
        <button class="btn btn-primary" onclick="openTailorModal(${job.id})">Tailor resume</button>
      </div>
    </div>

    <div class="card detail-card">
      <h3 class="card-title">${heading}</h3>
      <div class="reason-table">
        ${rows.map((r) => `<div class="reason-row"><strong>${r.label}</strong><div>${r.val}</div></div>`).join("")}
      </div>
      <div class="row wrap gap-xs mt-xs" style="align-items:center; padding-top:8px; border-top:1px solid var(--border, #e5e7eb);">
        <span class="small muted">Verdict correct?</span>
        <button type="button" class="btn btn-outline btn-xs verdict-feedback-btn" onclick="submitVerdictFeedback(${job.id}, '${esc(v.key)}', true)">✓ Yes</button>
        <button type="button" class="btn btn-outline btn-xs verdict-feedback-btn" onclick="submitVerdictFeedback(${job.id}, '${esc(v.key)}', false)">✕ No</button>
        <span id="verdict-feedback-status" class="small muted"></span>
      </div>
    </div>

    ${checklistHtml ? `
    <div class="card detail-card">
      <h3 class="card-title">Fresher checklist</h3>
      <div class="reason-table">${checklistHtml}</div>
    </div>` : ""}

    <div class="card detail-card">
      <h3 class="card-title">Projects to show for this job</h3>
      <div class="mt-xs">${projHtml}</div>
    </div>

    <div class="card detail-card">
      <h3 class="card-title">Skills</h3>
      <div class="skills-line">
        <span class="skills-label">You have</span>
        <div class="chips-wrap">${haveChips || `<span class="muted small">None detected</span>`}</div>
      </div>
      <div class="skills-line">
        <span class="skills-label">Do you know?</span>
        <div class="chips-wrap">
          ${missChips || `<span class="muted small">All listed skills matched</span>`}
          ${missing.length ? `<button type="button" class="link-btn" onclick="openTailorModal(${job.id})">I know these</button>` : ""}
        </div>
      </div>
    </div>

    <div class="card detail-card">
      <details class="jd-disclosure">
        <summary>Full job description</summary>
        <div class="jd-body">${renderStructuredJD(job.description)}</div>
      </details>
    </div>
  `;

  if (openMobile && window.innerWidth <= 860) {
    document.getElementById("split-view").classList.add("show-detail");
  }
  document.getElementById("jobs-list").innerHTML = state.jobs.map(renderJobCard).join("");
}

function closeMobileDetail() {
  document.getElementById("split-view").classList.remove("show-detail");
}

async function submitVerdictFeedback(jobId, verdict, isCorrect) {
  const statusEl = document.getElementById("verdict-feedback-status");
  try {
    const res = await api(`/api/jobs/${jobId}/verdict-feedback`, {
      method: "POST",
      body: JSON.stringify({ verdict, is_correct: isCorrect }),
    });
    if (statusEl) {
      statusEl.textContent = isCorrect
        ? `Saved ✓ Correct (${res.total_labels} labeled in ${res.file})`
        : `Saved ✕ Wrong — added to test set (${res.total_labels} labeled in ${res.file})`;
    }
  } catch (e) {
    if (statusEl) statusEl.textContent = `Save failed: ${e.message}`;
  }
}

async function markApplied(jobId) {
  await api(`/api/jobs/${jobId}`, { method: "PATCH", body: JSON.stringify({ status: "applied" }) });
  await loadStats();
  await selectJob(jobId, false);
}

async function loadJobs() {
  const sortVal = document.getElementById("sort-jobs")?.value || "newest";
  const hideStale = !!document.getElementById("hide-stale-30d")?.checked;
  const params = new URLSearchParams({ limit: "300", sort: sortVal });
  if (hideStale) params.set("hide_older_than_days", "30");
  if (state.whereFilters.length) params.set("locations", state.whereFilters.join(","));
  const q = document.getElementById("filter-q").value.trim();
  if (q) params.set("q", q);
  const data = await api(`/api/jobs?${params.toString()}`);

  const newBadge = document.getElementById("new-since-badge");
  if (newBadge) {
    const newCount = state.lastVisitIso
      ? data.jobs.filter((j) => j.created_at && j.created_at > state.lastVisitIso).length
      : 0;
    if (newCount > 0) {
      newBadge.textContent = `${newCount} new since last visit`;
      newBadge.classList.remove("hidden");
    } else if (data.hidden_stale > 0) {
      newBadge.textContent = `${data.hidden_stale} older than 30d hidden`;
      newBadge.classList.remove("hidden");
    } else {
      newBadge.classList.add("hidden");
    }
  }

  // Update verdict counts from single backend verdict
  const vc = data.verdict_counts || { apply: 0, check: 0, blocked: 0 };
  document.getElementById("count-apply").textContent = vc.apply || 0;
  document.getElementById("count-check").textContent = vc.check || 0;
  document.getElementById("count-blocked").textContent = vc.blocked || 0;
  document.getElementById("nav-elig-count").textContent = vc.apply || 0;

  let filtered = data.jobs.filter((j) => verdictOf(j).key === state.verdictFilter);
  state.jobs = filtered;

  const listEl = document.getElementById("jobs-list");
  if (!filtered.length) {
    const clearBtn = state.whereFilters.length
      ? ` <button type="button" class="link-btn" onclick="clearWhereFilters()">Clear location filter</button>`
      : "";
    listEl.innerHTML = `<div class="empty">No jobs match in <strong>${esc(state.verdictFilter)}</strong>.${clearBtn}</div>`;
    document.getElementById("job-detail").innerHTML = `<div class="empty">No job selected.</div>`;
    return;
  }

  listEl.innerHTML = filtered.map(renderJobCard).join("");
  const keepSelected = filtered.some((j) => j.id === state.selectedJobId);
  if (!keepSelected && window.innerWidth > 860) {
    await selectJob(filtered[0].id, false);
  }
}

/* ---------- Applications & Skill Gaps ---------- */
async function loadTracker() {
  const filter = document.getElementById("tracker-status-filter").value;
  const data = await api("/api/jobs?limit=300");
  const tracked = data.jobs.filter((j) =>
    filter ? j.status === filter : !["new", "skipped"].includes(j.status)
  );
  const container = document.getElementById("tracker-list");
  if (!tracked.length) {
    container.innerHTML = `<div class="card empty">No tracked applications yet. Click <strong>Mark applied</strong> on any job.</div>`;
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
          <div class="muted small">${esc(job.company)} · ${esc(job.location || "Remote")}</div>
        </div>
        <div class="row wrap gap-xs">
          <select class="input" onchange="updateJobStatus(${job.id}, this.value)">${statusOpts}</select>
          <button class="btn btn-primary" onclick="openTailorModal(${job.id})">Tailor resume</button>
          ${job.url ? `<a class="btn btn-outline" href="${esc(job.url)}" target="_blank" rel="noopener">Open ↗</a>` : ""}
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

/* ---------- Fetch & Manual JD ---------- */
async function previewExpandedQueries() {
  const box = document.getElementById("fetch-expand-preview");
  const toggle = document.getElementById("fetch-expand-tracks");
  if (!box || !toggle) return;
  if (!toggle.checked) {
    box.textContent = "Track expansion off — searching exact keyword only.";
    return;
  }
  const query = (document.getElementById("fetch-query")?.value || "").trim();
  try {
    const data = await api(`/api/fetch/expand?query=${encodeURIComponent(query)}`);
    const qs = (data.queries || []).slice(0, 6);
    box.innerHTML = qs.length
      ? `<strong>Expanded queries:</strong> ${qs.map((q) => `<span class="skill-chip">${esc(q)}</span>`).join(" ")}`
      : "";
  } catch {
    box.textContent = "";
  }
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
  const expandTracks = !!document.getElementById("fetch-expand-tracks")?.checked;
  btn.disabled = true;
  status.textContent = expandTracks
    ? "Expanding role-track queries & fetching in parallel..."
    : "Fetching sources in parallel...";
  try {
    const res = await api("/api/jobs/fetch", {
      method: "POST",
      body: JSON.stringify({ query, sources, limit_per_source: 25, expand_tracks: expandTracks }),
    });
    const details = Object.entries(res.sources)
      .map(([k, v]) => (v.error ? `${k}: ${v.fetched} (err)` : `${k}: ${v.fetched}`))
      .join(" · ");
    const expNote = res.expanded_queries && res.expanded_queries.length
      ? ` (${res.expanded_queries.length} expanded queries)`
      : "";
    status.textContent = `Added ${res.summary.inserted} new in ${res.summary.elapsed_sec || 0}s${expNote}. ${details}`;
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
    errEl.textContent = "Please enter both Job title and Company name.";
    return;
  }
  const btn = document.getElementById("btn-submit-manual");
  btn.disabled = true;
  try {
    const saved = await api("/api/jobs/manual", { method: "POST", body: JSON.stringify(payload) });
    closeManualModal();
    ["m-title", "m-company", "m-url", "m-desc"].forEach((id) => (document.getElementById(id).value = ""));
    const targetVerdict = (saved && saved.verdict) || "check";
    state.verdictFilter = targetVerdict;
    document.querySelectorAll(".verdict-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.verdict === targetVerdict);
    });
    await loadStats();
    await loadJobs();
    if (saved && saved.id) await selectJob(saved.id, true);
  } catch (e) {
    errEl.textContent = `Save failed: ${e.message}`;
  } finally {
    btn.disabled = false;
  }
}

/* ---------- Resume Studio ---------- */
function renderStudioChecklist(containerId, items, selectedIndices, clsName) {
  const wrap = document.getElementById(containerId);
  const selectedSet = new Set(selectedIndices || []);
  if (!items || !items.length) {
    wrap.innerHTML = `<span class="muted small">None listed</span>`;
    return;
  }
  wrap.innerHTML = items.map(
    (item) => `<label class="check skill-chip skill-have" style="cursor:pointer; flex-direction:column; align-items:flex-start; gap:2px;">
      <span><input type="checkbox" class="${clsName}" value="${item.index}" ${selectedSet.has(item.index) ? "checked" : ""} /> ${esc(item.label)}</span>
      ${item.reason ? `<span style="font-size:10.5px; opacity:0.85;">Why: ${esc(item.reason)}</span>` : ""}
    </label>`
  ).join("");
}

function renderSkillLines(skillLines) {
  document.getElementById("studio-skill-lines").innerHTML = (skillLines || [])
    .map((sl, idx) => `<div class="row gap-xs w-full">
      <input class="input studio-skill-label" data-idx="${idx}" style="width:170px;" value="${esc(sl.label)}" />
      <input class="input studio-skill-items flex-1" data-idx="${idx}" value="${esc(sl.items)}" />
    </div>`).join("");
}

function renderBulletDiffs() {
  const wrap = document.getElementById("studio-bullet-diffs");
  if (!wrap) return;
  const items = state.bulletRewrites || [];
  if (!items.length) {
    wrap.innerHTML = "";
    return;
  }
  wrap.innerHTML = items.map((it, idx) => {
    const accepted = !!state.bulletOverrides[it.key];
    const badgeCls = it.status === "rewritten" ? "pill-good" : (it.status === "rejected" ? "pill-bad" : "");
    const btnHtml = it.status === "rewritten"
      ? `<button type="button" class="btn btn-xs ${accepted ? "btn-primary" : "btn-outline"}" onclick="toggleBulletRewrite(${idx})">${accepted ? "Accepted ✓" : "Use rewrite"}</button>`
      : "";
    return `
      <div class="subcard" style="padding:8px;">
        <div class="row-between wrap gap-xs">
          <strong class="small">${esc(it.label)}</strong>
          <div class="row gap-xs" style="align-items:center;">
            <span class="pill-badge ${badgeCls}">${esc(it.status)}</span>
            ${btnHtml}
          </div>
        </div>
        <div class="small muted" style="margin-top:4px;"><strong>Before:</strong> ${esc(it.original)}</div>
        ${it.status === "rewritten" ? `<div class="small" style="margin-top:2px;"><strong>After:</strong> ${esc(it.rewritten)}</div>` : ""}
        ${it.status === "rejected" && it.rejected_candidate ? `<div class="small error-text" style="margin-top:2px;"><strong>Blocked:</strong> ${esc(it.rejected_candidate)} (${esc(it.reason)})</div>` : `<div class="small muted" style="margin-top:2px;">${esc(it.reason)}</div>`}
      </div>`;
  }).join("");
}

function toggleBulletRewrite(idx) {
  const it = state.bulletRewrites[idx];
  if (!it || it.status !== "rewritten") return;
  if (state.bulletOverrides[it.key]) {
    delete state.bulletOverrides[it.key];
  } else {
    state.bulletOverrides[it.key] = it.rewritten;
  }
  renderBulletDiffs();
  refreshPdfPreview();
}

async function rewriteStudioBullets() {
  if (!state.activeTailorJob) return;
  const btn = document.getElementById("btn-rewrite-bullets");
  const status = document.getElementById("rewrite-bullets-status");
  btn.disabled = true;
  status.textContent = "Rewriting bullets with fact-check guard...";
  try {
    const res = await api(`/api/jobs/${state.activeTailorJob.id}/rewrite-bullets`, {
      method: "POST",
      body: JSON.stringify({
        track_id: document.getElementById("tailor-track").value,
        selected_experience: Array.from(document.querySelectorAll(".studio-exp-check:checked")).map((el) => parseInt(el.value, 10)),
        selected_projects: Array.from(document.querySelectorAll(".studio-proj-check:checked")).map((el) => parseInt(el.value, 10)),
      }),
    });
    state.bulletRewrites = res.items || [];
    state.bulletOverrides = {};
    // Auto-accept verified rewrites so live preview updates right away (user can revert any line)
    state.bulletRewrites.forEach((it) => {
      if (it.status === "rewritten") state.bulletOverrides[it.key] = it.rewritten;
    });
    status.textContent = `Provider: ${res.provider} · ${res.rewritten_count} verified rewrite(s) · ${res.rejected_count} blocked by guard.`;
    renderBulletDiffs();
    refreshPdfPreview();
  } catch (e) {
    status.textContent = `Rewrite failed: ${e.message}`;
  } finally {
    btn.disabled = false;
  }
}

function collectStudioOverrides() {
  const skillLines = Array.from(document.querySelectorAll(".studio-skill-label")).map((lblEl) => {
    const idx = lblEl.dataset.idx;
    const itemsEl = document.querySelector(`.studio-skill-items[data-idx="${idx}"]`);
    return { label: lblEl.value.trim(), items: itemsEl ? itemsEl.value.trim() : "" };
  });
  return {
    template: document.getElementById("studio-template").value,
    headline: document.getElementById("studio-headline").value.trim(),
    summary: document.getElementById("studio-summary").value.trim(),
    skill_lines: skillLines,
    selected_experience: Array.from(document.querySelectorAll(".studio-exp-check:checked")).map((el) => parseInt(el.value, 10)),
    selected_projects: Array.from(document.querySelectorAll(".studio-proj-check:checked")).map((el) => parseInt(el.value, 10)),
    selected_certifications: Array.from(document.querySelectorAll(".studio-cert-check:checked")).map((el) => parseInt(el.value, 10)),
    bullet_overrides: { ...(state.bulletOverrides || {}) },
  };
}

function collectExtraSkills() {
  const checkedSkills = Array.from(document.querySelectorAll(".tailor-skill-check:checked")).map((el) => el.value);
  const customSkills = document.getElementById("tailor-custom-skills").value.split(",").map((s) => s.trim()).filter(Boolean);
  return [...checkedSkills, ...customSkills];
}

let previewBlobUrl = null;
async function refreshPdfPreview() {
  if (!state.activeTailorJob) return;
  const pageBadge = document.getElementById("studio-page-badge");
  const warnEl = document.getElementById("studio-overflow-warn");
  try {
    const res = await fetch(`/api/jobs/${state.activeTailorJob.id}/preview-pdf`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        track_id: document.getElementById("tailor-track").value,
        use_ollama: false,
        extra_skills: collectExtraSkills(),
        overrides: collectStudioOverrides(),
      }),
    });
    if (!res.ok) return;
    const pages = parseInt(res.headers.get("X-PDF-Pages") || "1", 10);
    const blob = await res.blob();
    if (previewBlobUrl) URL.revokeObjectURL(previewBlobUrl);
    previewBlobUrl = URL.createObjectURL(blob);
    document.getElementById("studio-pdf-frame").src = previewBlobUrl;

    pageBadge.classList.remove("hidden");
    if (pages > 1) {
      pageBadge.textContent = `${pages} pages (overflow)`;
      pageBadge.className = "pill-badge pill-bad";
      warnEl.classList.remove("hidden");
    } else {
      pageBadge.textContent = "1 page ✓";
      pageBadge.className = "pill-badge pill-good";
      warnEl.classList.add("hidden");
    }
  } catch {}
}

async function loadTailorDraft(trackOverride = "") {
  if (!state.activeTailorJob) return;
  const badge = document.getElementById("studio-summary-badge");
  badge.textContent = "Drafting...";
  try {
    const res = await api(`/api/jobs/${state.activeTailorJob.id}/tailor-draft`, {
      method: "POST",
      body: JSON.stringify({
        track_id: trackOverride,
        use_ollama: document.getElementById("tailor-ollama").checked,
      }),
    });
    const d = res.draft;
    if (d.track_id) document.getElementById("tailor-track").value = d.track_id;
    document.getElementById("studio-headline").value = d.headline || "";
    document.getElementById("studio-summary").value = d.summary || "";
    badge.textContent = d.summary_used_ollama
      ? "⚠ AI-generated (unverified — check every claim)"
      : "Deterministic 3-sentence summary (verified facts only)";
    renderStudioChecklist("studio-exp-list", res.options.experience, d.selected_experience, "studio-exp-check");
    renderStudioChecklist("studio-proj-list", res.options.projects, d.selected_projects, "studio-proj-check");
    renderStudioChecklist("studio-cert-list", res.options.certifications, d.selected_certifications, "studio-cert-check");
    renderSkillLines(d.skill_lines || []);
    await refreshPdfPreview();
  } catch (e) {
    badge.textContent = `Draft error: ${e.message}`;
  }
}

async function openTailorModal(jobId) {
  const data = await api(`/api/jobs/${jobId}`);
  state.activeTailorJob = data.job;
  document.getElementById("tailor-title").textContent = data.job.title;
  document.getElementById("tailor-subtitle").textContent = `${data.job.company} · ${skillRatioLabel(data.job)}`;

  const reqs = data.requirements || {};
  const chip = (arr, cls) => (arr || []).map((s) => `<span class="skill-chip ${cls}">${esc(s)}</span>`).join("");
  document.getElementById("studio-fit-breakdown").innerHTML = `
    <div class="small"><strong>Must-have:</strong><div class="chips-wrap mt-xs">${chip(reqs.must_have_matched, "skill-have") + chip(reqs.must_have_missing, "skill-miss") || `<span class="muted">Not separated</span>`}</div></div>
    <div class="small mt-xs"><strong>Nice-to-have:</strong><div class="chips-wrap mt-xs">${chip(reqs.nice_matched, "skill-have") + chip(reqs.nice_missing, "pill-soft") || `<span class="muted">None listed</span>`}</div></div>
  `;

  const missingWrap = document.getElementById("tailor-missing-skills");
  const missing = data.job.missing_skills || [];
  missingWrap.innerHTML = missing.length
    ? missing.map((s) => `<label class="check skill-chip skill-miss" style="cursor:pointer;"><input type="checkbox" class="tailor-skill-check" value="${esc(s)}" /> ${esc(s)}</label>`).join("")
    : `<span class="muted small">No missing catalog skills.</span>`;
  document.getElementById("tailor-custom-skills").value = "";
  document.getElementById("tailor-result").classList.add("hidden");

  // Populate certification suggestions
  const certSugg = [
    "ISTQB Foundation Level",
    "AWS Cloud Practitioner",
    "Google Data Analytics",
    "CompTIA Security+",
    "Postman API Student Expert",
  ];
  document.getElementById("cert-suggestions").innerHTML = certSugg
    .map((c) => `<button type="button" class="where-chip" onclick="document.getElementById('new-cert-name').value='${esc(c)}'">${esc(c)}</button>`)
    .join("");

  // Switch to full-page Resume Studio tab
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
  document.getElementById("tab-studio").classList.add("active");
  window.scrollTo(0, 0);

  await loadTailorDraft("");
}

function closeTailorModal() {
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
  document.getElementById("tab-jobs").classList.add("active");
}

async function saveNewProjectToProfile() {
  const name = document.getElementById("new-proj-name").value.trim();
  const tech = document.getElementById("new-proj-tech").value.split(",").map((s) => s.trim()).filter(Boolean);
  const bullet = document.getElementById("new-proj-bullet").value.trim();
  if (!name) return;
  if (!window.confirm(`Save project "${name}" to your Master Profile (data/profile.yaml)?`)) return;
  const p = JSON.parse(JSON.stringify(state.profile || {}));
  p.projects = p.projects || [];
  p.projects.push({
    name,
    tech,
    tracks: [document.getElementById("tailor-track").value || "qa"],
    link: "",
    bullets: bullet ? [bullet] : [],
  });
  const saved = await api("/api/profile", { method: "PUT", body: JSON.stringify(p) });
  state.profile = saved.profile;
  populateProfileForm(saved.profile);
  document.getElementById("studio-add-proj-box").classList.add("hidden");
  ["new-proj-name", "new-proj-tech", "new-proj-bullet"].forEach((id) => (document.getElementById(id).value = ""));
  await loadTailorDraft(document.getElementById("tailor-track").value);
}

async function saveNewCertToProfile() {
  const name = document.getElementById("new-cert-name").value.trim();
  if (!name) return;
  if (!window.confirm(`Save certification "${name}" to your Master Profile (data/profile.yaml)?`)) return;
  const p = JSON.parse(JSON.stringify(state.profile || {}));
  p.certifications = p.certifications || [];
  p.certifications.push({
    name,
    tracks: [document.getElementById("tailor-track").value || "qa"],
  });
  const saved = await api("/api/profile", { method: "PUT", body: JSON.stringify(p) });
  state.profile = saved.profile;
  populateProfileForm(saved.profile);
  document.getElementById("studio-add-cert-box").classList.add("hidden");
  document.getElementById("new-cert-name").value = "";
  await loadTailorDraft(document.getElementById("tailor-track").value);
}

async function generatePack() {
  if (!state.activeTailorJob) return;
  const btn = document.getElementById("btn-generate-pack");
  btn.disabled = true;
  btn.textContent = "Exporting...";
  try {
    const res = await api(`/api/jobs/${state.activeTailorJob.id}/tailor`, {
      method: "POST",
      body: JSON.stringify({
        track_id: document.getElementById("tailor-track").value,
        use_ollama: document.getElementById("tailor-ollama").checked,
        extra_skills: collectExtraSkills(),
        persist_extra_skills: document.getElementById("tailor-persist-skills").checked,
        overrides: collectStudioOverrides(),
      }),
    });
    document.getElementById("tailor-pdf-link").href = res.download_url;
    document.getElementById("tailor-cover-note").value = res.cover_note;
    const badge = document.getElementById("tailor-engine-badge");
    badge.textContent = res.used_ollama ? "PDF + AI note (unverified)" : "PDF + cover note ready";
    badge.className = res.used_ollama ? "pill-badge pill-warn" : "pill-badge pill-good";
    document.getElementById("tailor-result").classList.remove("hidden");
    if (res.saved_to_profile && res.saved_to_profile.length) {
      await loadProfile();
      await loadJobs();
      await loadStats();
    }
  } finally {
    btn.disabled = false;
    btn.textContent = "Export PDF + note";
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
}

/* ---------- Boot ---------- */
document.addEventListener("DOMContentLoaded", async () => {
  try {
    state.lastVisitIso = localStorage.getItem("gethired_last_visit");
    localStorage.setItem("gethired_last_visit", new Date().toISOString());
  } catch {}
  initTheme();
  initTabs();
  renderWhereChips();

  const sortSel = document.getElementById("sort-jobs");
  if (sortSel) sortSel.addEventListener("change", loadJobs);
  const staleChk = document.getElementById("hide-stale-30d");
  if (staleChk) staleChk.addEventListener("change", loadJobs);

  document.getElementById("btn-toggle-fetch").addEventListener("click", () => {
    const drawer = document.getElementById("fetch-drawer");
    drawer.classList.toggle("hidden");
    if (!drawer.classList.contains("hidden")) previewExpandedQueries();
  });
  const expandToggle = document.getElementById("fetch-expand-tracks");
  if (expandToggle) expandToggle.addEventListener("change", previewExpandedQueries);
  const fetchQueryInput = document.getElementById("fetch-query");
  if (fetchQueryInput) fetchQueryInput.addEventListener("input", previewExpandedQueries);
  document.getElementById("btn-add-where").addEventListener("click", () => {
    const picker = document.getElementById("location-picker");
    picker.classList.toggle("hidden");
    if (!picker.classList.contains("hidden")) {
      renderLocationPicker();
      document.getElementById("loc-search")?.focus();
    }
  });
  document.getElementById("loc-search")?.addEventListener("input", renderLocationPicker);
  document.getElementById("btn-loc-clear")?.addEventListener("click", clearWhereFilters);
  document.getElementById("btn-loc-done")?.addEventListener("click", () => {
    document.getElementById("location-picker")?.classList.add("hidden");
  });
  document.querySelectorAll(".verdict-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".verdict-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.verdictFilter = btn.dataset.verdict;
      loadJobs();
    });
  });

  document.getElementById("btn-fetch").addEventListener("click", fetchLiveJobs);
  document.getElementById("btn-open-manual").addEventListener("click", openManualModal);
  document.getElementById("btn-submit-manual").addEventListener("click", submitManualJob);
  document.getElementById("btn-save-profile").addEventListener("click", saveProfile);
  document.getElementById("btn-mode-form").addEventListener("click", () => setProfileMode(false));
  document.getElementById("btn-toggle-json").addEventListener("click", () => setProfileMode(true));
  document.getElementById("profile-pdf-upload").addEventListener("change", uploadProfilePdf);
  document.getElementById("btn-refresh-gaps").addEventListener("click", loadSkillGaps);
  document.getElementById("gaps-track").addEventListener("change", loadSkillGaps);
  document.getElementById("tracker-status-filter").addEventListener("change", loadTracker);
  document.getElementById("btn-generate-pack").addEventListener("click", generatePack);
  document.getElementById("btn-studio-back").addEventListener("click", closeTailorModal);
  document.getElementById("btn-refresh-preview").addEventListener("click", refreshPdfPreview);
  document.getElementById("studio-template").addEventListener("change", refreshPdfPreview);
  document.getElementById("btn-refresh-draft").addEventListener("click", () => loadTailorDraft(document.getElementById("tailor-track").value));
  document.getElementById("tailor-track").addEventListener("change", () => loadTailorDraft(document.getElementById("tailor-track").value));
  document.getElementById("btn-add-project").addEventListener("click", () => document.getElementById("studio-add-proj-box").classList.toggle("hidden"));
  document.getElementById("btn-cancel-add-proj").addEventListener("click", () => document.getElementById("studio-add-proj-box").classList.add("hidden"));
  document.getElementById("btn-save-add-proj").addEventListener("click", saveNewProjectToProfile);
  document.getElementById("btn-add-cert").addEventListener("click", () => document.getElementById("studio-add-cert-box").classList.toggle("hidden"));
  document.getElementById("btn-cancel-add-cert").addEventListener("click", () => document.getElementById("studio-add-cert-box").classList.add("hidden"));
  document.getElementById("btn-save-add-cert").addEventListener("click", saveNewCertToProfile);
  document.getElementById("btn-rewrite-bullets")?.addEventListener("click", rewriteStudioBullets);
  document.getElementById("btn-add-skill-cat")?.addEventListener("click", addSkillCat);
  document.getElementById("btn-pf-add-project")?.addEventListener("click", addProfileProject);
  document.getElementById("btn-pf-import-github")?.addEventListener("click", importGithubToReview);
  document.getElementById("btn-copy-cover").addEventListener("click", () => {
    navigator.clipboard.writeText(document.getElementById("tailor-cover-note").value);
  });
  document.getElementById("filter-q").addEventListener("input", loadJobs);
  document.getElementById("fetch-query").addEventListener("input", updatePortalLinks);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeManualModal();
      closeTailorModal();
    }
  });

  updatePortalLinks();
  await loadProfile();
  await loadStats();
  await loadJobs();
});
