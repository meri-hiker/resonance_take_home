/* Claim Assistant front end. No build step; user-entered text is only ever set with textContent. */

"use strict";

// ---------- helpers ----------

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") el.className = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (value === true) el.setAttribute(key, "");
    else el.setAttribute(key, value);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

async function api(path, options = {}) {
  const init = { headers: { "Content-Type": "application/json" }, method: options.method || "GET" };
  if (options.body) init.body = JSON.stringify(options.body);
  let res;
  try {
    res = await fetch("/api" + path, init);
  } catch (err) {
    throw new Error("Could not reach the server. Check that the app is still running.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status}).`);
  return data;
}

const main = () => document.getElementById("main");
const announce = (text) => {
  const live = document.getElementById("live");
  live.textContent = "";
  setTimeout(() => (live.textContent = text), 50);
};

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const pad = (n) => String(n).padStart(2, "0");

function fmtDateTime(text) {
  const m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(text || "");
  return m ? `${+m[3]} ${MONTHS[+m[2] - 1]} ${m[1]}, ${m[4]}:${m[5]}` : text || "";
}
function fmtDuration(minutes) {
  const hrs = Math.floor(minutes / 60), mins = minutes % 60;
  return hrs ? `${hrs} h ${mins} min` : `${mins} min`;
}
function toLocalInput(date) {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}
function money(value) {
  return value === null || value === undefined ? "" : "$" + Number(value).toFixed(2);
}
function show(value) {
  return value === null || value === undefined || value === "" ? "Not provided" : String(value);
}
function initials(name) {
  const parts = name.replace(/[^\p{L}\s-]/gu, "").split(/[\s-]+/).filter(Boolean);
  return ((parts[0] || "?")[0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}
function debounce(fn, ms) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}
const store = {
  get: (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } },
  set: (k, v) => { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (e) { /* storage blocked */ } },
};

let CONFIG = null;
let cleanup = []; // timers and listeners for the page on screen

function onLeave(fn) { cleanup.push(fn); }

// ---------- badges ----------

function recommendationBadge(recommendation) {
  let tone = "review";
  if (recommendation === "Accept") tone = "ok";
  else if (recommendation === "Reject") tone = "risk";
  return h("span", { class: `badge badge--${tone}` }, recommendation);
}
function statusBadge(status) {
  const paid = status === "paid";
  return h("span", { class: `badge badge--${paid ? "ok" : "risk"}` }, paid ? "Paid" : status === "denied" ? "Denied" : show(status));
}

// ---------- router ----------

const routes = { "/": renderHome, "/caregiver": renderCaregiver, "/agency": renderAgency };

async function route() {
  cleanup.forEach((fn) => fn());
  cleanup = [];
  const path = location.hash.slice(1) || "/";
  const nav = document.getElementById("header-nav");
  nav.replaceChildren();
  main().replaceChildren();
  try {
    if (!CONFIG) CONFIG = await api("/config");
    await (routes[path] || renderHome)();
  } catch (err) {
    main().replaceChildren(h("div", { class: "form-error", role: "alert" }, err.message));
  }
  const heading = main().querySelector("h1");
  if (heading) { heading.setAttribute("tabindex", "-1"); heading.focus({ preventScroll: true }); }
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);
window.addEventListener("DOMContentLoaded", route);

function setNav(roleText) {
  const nav = document.getElementById("header-nav");
  nav.replaceChildren(
    h("span", { class: "nav-role" }, roleText),
    h("a", { class: "link-button link-button--light", href: "#/" }, "Switch role")
  );
}

// ---------- home ----------

function renderHome() {
  document.title = "Claim Assistant";
  main().append(
    h("section", { class: "home" },
      h("p", { class: "eyebrow" }, "Claim Assistant"),
      h("h1", null, "Who are you today?"),
      h("p", { class: "lede" }, "Caregivers record their visits. Agency billing teams turn those visits into claims, and the Assistant checks each claim for likely denials before it is sent."),
      h("div", { class: "role-grid" },
        h("a", { class: "role-card", href: "#/caregiver" },
          h("span", { class: "role-card__title" }, "Caregiver"),
          h("span", { class: "role-card__text" }, "Clock in and out of a visit, add the visit details and send them to your agency."),
          h("span", { class: "role-card__go" }, "Continue as a caregiver →")),
        h("a", { class: "role-card", href: "#/agency" },
          h("span", { class: "role-card__title" }, "Agency admin"),
          h("span", { class: "role-card__text" }, "Turn visits into claims, see what the Assistant expects to be denied and look back at past claims."),
          h("span", { class: "role-card__go" }, "Continue as an admin →"))
      )
    )
  );
}

// ======================================================================
// Caregiver
// ======================================================================

async function renderCaregiver() {
  document.title = "Caregiver · Claim Assistant";
  const selected = store.get("caregiver");
  if (!selected) return renderCaregiverPicker();
  let profile;
  try {
    profile = await api(`/caregivers/${encodeURIComponent(selected)}`);
  } catch (err) {
    store.set("caregiver", null);
    return renderCaregiverPicker();
  }
  return renderCaregiverVisit(profile);
}

async function renderCaregiverPicker() {
  setNav("Caregiver");
  const caregivers = await api("/caregivers");
  let query = "";
  let limit = 24;
  const search = h("input", { id: "cg-search", type: "search", autocomplete: "off", placeholder: "Start typing your name or ID" });
  const results = h("ul", { class: "picker-grid" });
  const more = h("button", { class: "btn btn--secondary", type: "button", onclick: () => { limit += 24; draw(); } }, "Show more caregivers");
  const status = h("p", { class: "hint", "aria-live": "polite" });
  const moreWrap = h("p", { style: "margin-top:1.25rem;text-align:center" }, more);

  function choose(c) {
    store.set("caregiver", c.caregiver_id);
    renderRoute();
  }

  function draw() {
    const q = query.trim().toLowerCase();
    const matches = caregivers.filter((c) => !q || c.name.toLowerCase().includes(q) || c.caregiver_id.toLowerCase().includes(q));
    results.replaceChildren(
      ...matches.slice(0, limit).map((c) =>
        h("li", null,
          h("div", { class: "card person" },
            h("div", { class: "person__top" },
              h("span", { class: "avatar", "aria-hidden": "true" }, initials(c.name)),
              h("div", null, h("div", { class: "person__name" }, c.name), h("div", { class: "person__role" }, c.role))),
            h("p", { class: "person__facts" },
              `${c.caregiver_id}`, c.years_experience ? ` · ${c.years_experience} years` : "", c.languages.length ? ` · ${c.languages.join(", ")}` : ""),
            h("button", { class: "btn btn--small", type: "button", "aria-label": `Continue as ${c.name}`, onclick: () => choose(c) }, "This is me")
          )
        )
      )
    );
    status.textContent = matches.length ? `Showing ${Math.min(limit, matches.length)} of ${matches.length} caregivers.` : "No caregiver matches that search.";
    moreWrap.hidden = matches.length <= limit;
  }
  search.addEventListener("input", debounce(() => { query = search.value; limit = 24; draw(); }, 120));

  main().append(
    h("div", { class: "page-head" },
      h("div", null,
        h("p", { class: "eyebrow" }, "Caregiver"),
        h("h1", null, "Which caregiver are you?"),
        h("p", { class: "lede" }, "Pick your profile. Your caregiver ID will be filled in on every visit you record."))
    ),
    h("div", { style: "max-width:28rem" }, h("label", { for: "cg-search" }, "Find your profile"), search, status),
    results,
    moreWrap
  );
  draw();
}

function renderRoute() { route(); }

async function renderCaregiverVisit(profile) {
  setNav(profile.name);
  const id = profile.caregiver_id;
  const keyIn = `clockIn:${id}`, keyOut = `clockOut:${id}`, keyAdded = `clockAdded:${id}`; // keyAdded: demo minutes added on top of real time
  const addedMinutes = () => Number(store.get(keyAdded)) || 0;

  const container = h("div", { class: "stack" });
  const recent = h("div");
  const flash = h("div", { "aria-live": "polite" });

  main().append(
    h("div", { class: "page-head" },
      h("div", null, h("p", { class: "eyebrow" }, "Caregiver"), h("h1", null, `Hello, ${profile.name.split(" ")[0]}`)),
      h("button", { class: "btn btn--secondary", type: "button", onclick: () => { store.set("caregiver", null); renderRoute(); } }, "Switch caregiver")
    ),
    h("div", { class: "stack" },
      h("section", { class: "card profile", "aria-label": "Your profile" },
        h("span", { class: "avatar avatar--large", "aria-hidden": "true" }, initials(profile.name)),
        h("div", { class: "profile__body" },
          h("h2", null, profile.name),
          h("p", { class: "muted" }, `${profile.role} · ${profile.caregiver_id}` + (profile.years_experience ? ` · ${profile.years_experience} years of experience` : "")),
          profile.bio ? h("p", { style: "margin-top:0.5rem" }, profile.bio) : null,
          h("div", { class: "chips" }, [...profile.specialties, ...profile.languages].map((t) => h("span", { class: "chip" }, t)))
        )
      ),
      flash,
      container,
      h("section", { "aria-labelledby": "recent-h" }, h("h2", { id: "recent-h", style: "margin-bottom:0.9rem" }, "Visits you have sent"), recent)
    )
  );

  async function drawRecent() {
    const visits = await api(`/caregivers/${id}/visits`);
    if (!visits.length) {
      recent.replaceChildren(h("p", { class: "empty" }, "Visits you submit in this app will be listed here."));
      return;
    }
    recent.replaceChildren(
      h("div", { class: "table-scroll", role: "region", "aria-label": "Visits you have sent", tabindex: "0" },
        h("table", null,
          h("thead", null, h("tr", null, ["Visit", "Patient", "Service", "Clock in", "Clock out", "Status"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", null, visits.map((v) =>
            h("tr", null,
              h("td", { class: "mono" }, v.visit_id), h("td", null, v.patient_id), h("td", null, `${v.service_label} (${v.service_code})`),
              h("td", null, fmtDateTime(v.clock_in)), h("td", null, fmtDateTime(v.clock_out)),
              h("td", null, v.claim_id ? h("span", { class: "badge badge--ok" }, "Claim created") : h("span", { class: "badge badge--neutral" }, "Sent to agency"))
            )))
        )
      )
    );
  }

  function drawClock() {
    container.replaceChildren();
    const inAt = Number(store.get(keyIn));
    const outAt = Number(store.get(keyOut));

    if (!inAt) {
      container.append(
        h("section", { class: "card clock", "aria-labelledby": "clock-h" },
          h("h2", { id: "clock-h", class: "visually-hidden" }, "Visit clock"),
          h("p", { class: "clock__state" }, "You are not clocked in"),
          h("p", { class: "clock__time", "aria-hidden": "true" }, "00:00:00"),
          h("p", { class: "clock__since" }, "Clock in when you arrive at the patient's home."),
          h("button", { class: "btn btn--large", type: "button", onclick: () => { store.set(keyIn, String(Date.now())); store.set(keyOut, null); store.set(keyAdded, null); flash.replaceChildren(); drawClock(); announce("Clocked in."); } }, "Clock in")
        )
      );
      return;
    }

    if (!outAt) {
      const time = h("p", { class: "clock__time", role: "timer", "aria-label": "Time on this visit" });
      const tick = () => {
        const s = Math.max(0, Math.floor((Date.now() - inAt) / 1000) + addedMinutes() * 60);
        time.textContent = `${pad(Math.floor(s / 3600))}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}`;
      };
      tick();
      const timer = setInterval(tick, 1000);
      onLeave(() => clearInterval(timer));
      const since = new Date(inAt);
      const addedNote = h("p", { class: "hint", "aria-live": "polite", style: "margin:0.5rem 0 0" });
      const showAdded = () => { addedNote.textContent = addedMinutes() ? `Demo: ${addedMinutes()} minutes added to this visit.` : ""; };
      showAdded();
      const addTime = h("button", { class: "btn btn--secondary btn--large", type: "button", onclick: () => {
        store.set(keyAdded, String(addedMinutes() + 15)); tick(); showAdded();
        announce(`15 minutes added. ${addedMinutes()} minutes added in total.`);
      } }, "+15 minutes");
      container.append(
        h("section", { class: "card clock clock--active", "aria-labelledby": "clock-h" },
          h("h2", { id: "clock-h", class: "visually-hidden" }, "Visit clock"),
          h("p", { class: "clock__state" }, "Visit in progress"),
          time,
          h("p", { class: "clock__since" }, `Clocked in at ${pad(since.getHours())}:${pad(since.getMinutes())}`),
          addedNote,
          h("div", { class: "form-actions", style: "justify-content:center;margin-top:1rem" },
            addTime,
          h("button", { class: "btn btn--large", type: "button", onclick: () => { clearInterval(timer); store.set(keyOut, String(Date.now() + addedMinutes() * 60000)); drawClock(); announce("Clocked out. Fill in the visit details."); } }, "Clock out"))
        )
      );
      return;
    }

    container.append(visitForm(inAt, outAt));
    container.querySelector("form input:not([readonly])")?.focus();
  }

  function visitForm(inAt, outAt) {
    const patientList = h("datalist", { id: "patients" }, profile.patients.map((p) => h("option", { value: p.patient_id, label: `Agency ${p.agency_id}` })));
    const agencyOf = Object.fromEntries(profile.patients.map((p) => [p.patient_id, p.agency_id]));
    const errorBox = h("div", { "aria-live": "assertive" });
    const submit = h("button", { class: "btn", type: "submit" }, "Send visit to agency");
    const f = {
      visit_id: h("input", { id: "f-visit", value: "Assigned when you send it", readonly: true }),
      caregiver_id: h("input", { id: "f-cg", value: id, readonly: true }),
      patient_id: h("input", { id: "f-patient", list: "patients", required: true, autocomplete: "off", placeholder: "For example PT0081" }),
      service_code: h("select", { id: "f-service", required: true },
        h("option", { value: "" }, "Choose a service"),
        CONFIG.services.map((s) => h("option", { value: s.code }, `${s.label} (${s.code})`))),
      clock_in: h("input", { id: "f-in", type: "datetime-local", required: true, value: toLocalInput(new Date(inAt)) }),
      clock_out: h("input", { id: "f-out", type: "datetime-local", required: true, value: toLocalInput(new Date(outAt)) }),
      verification_status: h("select", { id: "f-status", required: true },
        CONFIG.verification_statuses.map((s) => h("option", { value: s }, s.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase())))),
    };
    const field = (key, label, hint, extra) => h("div", { class: extra }, h("label", { for: f[key].id }, label), f[key], hint ? h("p", { class: "hint" }, hint) : null);
    const patientHint = h("p", { class: "hint", id: "patient-hint", "aria-live": "polite" },
      profile.patients.length ? "Choose a patient you have visited, or type an ID. The visit goes to that patient's agency." : "Type the patient's ID. The visit goes to that patient's agency.");
    f.patient_id.setAttribute("aria-describedby", "patient-hint");
    f.patient_id.addEventListener("input", () => {
      const agency = agencyOf[f.patient_id.value.trim()];
      patientHint.textContent = agency
        ? `${f.patient_id.value.trim()} is with agency ${agency}. The visit will be sent there.`
        : "Choose a patient you have visited, or type an ID. The visit goes to that patient's agency.";
    });

    const form = h("form", { class: "card", novalidate: true, "aria-labelledby": "visit-h" },
      h("h2", { id: "visit-h" }, "Visit details"),
      h("p", { class: "muted", style: "margin:0.4rem 0 1.4rem" }, "Check each field. These details become the visit record your agency bills from."),
      patientList,
      h("div", { class: "field-grid" },
        field("visit_id", "Visit ID", "A number is given when you send the visit."),
        field("caregiver_id", "Caregiver ID", "Filled in for you."),
        h("div", null, h("label", { for: f.patient_id.id }, "Patient ID"), f.patient_id, patientHint),
        field("service_code", "Service code"),
        field("clock_in", "Clock in"),
        field("clock_out", "Clock out"),
        field("verification_status", "Verification status")
      ),
      errorBox,
      h("div", { class: "form-actions" },
        h("button", { class: "btn btn--secondary", type: "button", onclick: () => {
          if (confirm("Discard this visit? The clock times will be lost.")) { store.set(keyIn, null); store.set(keyOut, null); store.set(keyAdded, null); drawClock(); }
        } }, "Discard visit"),
        submit)
    );

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      errorBox.replaceChildren();
      const body = {};
      for (const key of ["caregiver_id", "patient_id", "service_code", "clock_in", "clock_out", "verification_status"]) body[key] = f[key].value;
      const problems = [];
      if (!body.patient_id.trim()) problems.push("Enter the patient ID.");
      if (!body.service_code) problems.push("Choose a service.");
      if (!body.clock_in || !body.clock_out) problems.push("Both clock times are needed.");
      else if (body.clock_out <= body.clock_in) problems.push("Clock out must be after clock in.");
      if (problems.length) { errorBox.replaceChildren(h("div", { class: "form-error", role: "alert" }, problems.join(" "))); return; }
      submit.disabled = true;
      submit.textContent = "Sending…";
      try {
        const visit = await api("/visits", { method: "POST", body });
        store.set(keyIn, null); store.set(keyOut, null); store.set(keyAdded, null);
        flash.replaceChildren(h("div", { class: "success", role: "status" },
          `Visit ${visit.visit_id} for ${visit.patient_id} was sent to agency ${visit.agency_id}. The agency will turn it into a claim.`));
        announce(`Visit ${visit.visit_id} sent.`);
        drawClock();
        drawRecent();
        window.scrollTo({ top: 0, behavior: "smooth" });
      } catch (err) {
        errorBox.replaceChildren(h("div", { class: "form-error", role: "alert" }, err.message));
        submit.disabled = false;
        submit.textContent = "Send visit to agency";
      }
    });
    return form;
  }

  drawClock();
  await drawRecent();
}

// ======================================================================
// Agency
// ======================================================================

const agencyState = { agency: null, tab: "visits", expandedClaim: null, newClaim: null, history: { status: "all", query: "", limit: 50 } };

async function renderAgency() {
  document.title = "Agency · Claim Assistant";
  setNav("Agency admin");
  let waiting = await api("/agencies/summary");
  agencyState.agency = store.get("agency");
  if (!CONFIG.agencies.includes(agencyState.agency)) {
    // First visit: open the agency that has visits waiting, if any.
    agencyState.agency = CONFIG.agencies.find((a) => waiting[a] > 0) || CONFIG.agencies[0];
  }

  const select = h("select", { id: "agency-select" });
  const notice = h("div", { "aria-live": "polite" });
  function drawAgencyPicker() {
    select.replaceChildren(...CONFIG.agencies.map((a) =>
      h("option", { value: a, selected: a === agencyState.agency }, waiting[a] ? `${a} · ${waiting[a]} visit${waiting[a] === 1 ? "" : "s"} to bill` : a)));
    const elsewhere = CONFIG.agencies.filter((a) => a !== agencyState.agency && waiting[a] > 0);
    notice.replaceChildren(...elsewhere.map((a) =>
      h("div", { class: "form-note", style: "margin:0 0 1rem" },
        `${waiting[a]} visit${waiting[a] === 1 ? " is" : "s are"} waiting at ${a}. `,
        h("button", { class: "link-button", type: "button", onclick: () => { select.value = a; select.dispatchEvent(new Event("change")); } }, `Switch to ${a}`))));
  }
  select.addEventListener("change", () => {
    agencyState.agency = select.value; store.set("agency", select.value);
    agencyState.expandedClaim = null; agencyState.newClaim = null; agencyState.tab = "visits";
    loadAll();
  });

  const tabsEl = h("div", { class: "tabs", role: "tablist", "aria-label": "Agency workspace" });
  const panel = h("div", { role: "tabpanel", id: "agency-panel", tabindex: "-1" });
  const dialogHost = h("div");

  main().append(
    h("div", { class: "page-head" },
      h("div", null, h("p", { class: "eyebrow" }, "Agency admin"), h("h1", null, "Agency workspace"),
        h("p", { class: "lede" }, "Turn caregiver visits into claims. The Assistant checks each one and says whether it is likely to be paid.")),
      h("div", { style: "min-width:12rem" }, h("label", { for: "agency-select" }, "Agency"), select)
    ),
    notice, tabsEl, panel, dialogHost
  );

  const data = { visits: [], claims: [], history: null };
  const TABS = [
    ["visits", "Visits to bill", () => data.visits.filter((v) => !v.claim_id).length],
    ["claims", "Claims checked", () => data.claims.length],
    ["history", "Claim history", () => (data.history ? data.history.length : null)],
  ];

  function drawTabs() {
    tabsEl.replaceChildren(...TABS.map(([key, label, count]) => {
      const n = count();
      const selected = agencyState.tab === key;
      return h("button", {
        class: "tab", role: "tab", id: `tab-${key}`, type: "button", "aria-selected": String(selected), "aria-controls": "agency-panel",
        tabindex: selected ? "0" : "-1", onclick: () => switchTab(key),
      }, label, n !== null ? h("span", { class: "tab__count" }, n) : null);
    }));
    panel.setAttribute("aria-labelledby", `tab-${agencyState.tab}`);
  }
  tabsEl.addEventListener("keydown", (e) => {
    const keys = TABS.map((t) => t[0]);
    let i = keys.indexOf(agencyState.tab);
    if (e.key === "ArrowRight") i = (i + 1) % keys.length;
    else if (e.key === "ArrowLeft") i = (i + keys.length - 1) % keys.length;
    else if (e.key === "Home") i = 0;
    else if (e.key === "End") i = keys.length - 1;
    else return;
    e.preventDefault();
    switchTab(keys[i]);
    document.getElementById(`tab-${keys[i]}`).focus();
  });

  function switchTab(key) { agencyState.tab = key; drawTabs(); drawPanel(); }

  function drawPanel() {
    panel.replaceChildren();
    if (agencyState.tab === "visits") panel.append(visitsPanel());
    else if (agencyState.tab === "claims") panel.append(claimsPanel());
    else panel.append(historyPanel());
  }

  async function loadAll() {
    panel.replaceChildren(h("p", { class: "empty" }, "Loading…"));
    const a = encodeURIComponent(agencyState.agency);
    [data.visits, data.claims, data.history, waiting] = await Promise.all([api(`/agencies/${a}/visits`), api(`/agencies/${a}/claims`), api(`/agencies/${a}/history`), api("/agencies/summary")]);
    drawAgencyPicker();
    drawTabs();
    drawPanel();
  }

  // ----- visits -----

  function visitsPanel() {
    const head = h("div", { class: "panel-head" },
      h("div", null, h("h2", null, "Visits to bill"),
        h("p", null, "Visits sent by caregivers appear here. A visit may not have been verified, so the Assistant checks it again when you create the claim.")),
      h("button", { class: "btn btn--secondary", type: "button", onclick: () => openClaimDialog(null) }, "Create a claim without a visit"));
    if (!data.visits.length) {
      return h("div", null, head, h("p", { class: "empty" }, "No visits yet. When a caregiver sends a visit for one of this agency's patients it will appear here."));
    }
    return h("div", null, head,
      h("div", { class: "table-scroll", role: "region", "aria-label": "Visits to bill", tabindex: "0" },
        h("table", null,
          h("thead", null, h("tr", null, ["Visit", "Caregiver", "Patient", "Service", "Clock in", "Duration", "Verification", "Claim"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", null, data.visits.map((v) =>
            h("tr", null,
              h("td", { class: "mono" }, v.visit_id),
              h("td", null, v.caregiver_name, h("div", { class: "muted mono" }, v.caregiver_id)),
              h("td", null, v.patient_id),
              h("td", null, v.service_label, h("div", { class: "muted mono" }, v.service_code)),
              h("td", null, fmtDateTime(v.clock_in)),
              h("td", null, fmtDuration(v.minutes)),
              h("td", null, h("span", { class: `badge badge--${v.verification_status === "verified" ? "ok" : v.verification_status === "rejected" ? "risk" : "review"}` }, v.verification_status.replace(/_/g, " "))),
              h("td", null, v.claim_id
                ? h("button", { class: "link-button", type: "button", onclick: () => { agencyState.expandedClaim = v.claim_id; switchTab("claims"); } }, `View ${v.claim_id}`)
                : h("button", { class: "btn btn--small", type: "button", "aria-label": `Create claim for visit ${v.visit_id}`, onclick: () => openClaimDialog(v) }, "Create claim"))
            )))
        )
      )
    );
  }

  // ----- claim dialog -----

  async function openClaimDialog(visit) {
    const a = encodeURIComponent(agencyState.agency);
    const { draft, rates } = await api(`/agencies/${a}/claim-draft` + (visit ? `?visit_id=${encodeURIComponent(visit.visit_id)}` : ""));
    const opener = document.activeElement;
    const dialog = h("dialog", { "aria-labelledby": "claim-h" });
    const errorBox = h("div", { "aria-live": "assertive" });
    const progress = h("div", { "aria-live": "polite" });
    const submit = h("button", { class: "btn", type: "submit" }, "Send to the Assistant");
    let billedEdited = false;

    const inputs = {
      claim_id: h("input", { id: "c-claim", value: "Assigned when sent", readonly: true }),
      agency_id: h("input", { id: "c-agency", value: draft.agency_id, readonly: true }),
      payer: h("input", { id: "c-payer", list: "payer-options", value: draft.payer, autocomplete: "off" }),
      patient_id: h("input", { id: "c-patient", value: draft.patient_id, autocomplete: "off" }),
      service_code: h("input", { id: "c-service", list: "service-options", value: draft.service_code, autocomplete: "off" }),
      date_of_service: h("input", { id: "c-dos", type: "date", value: draft.date_of_service }),
      submitted_date: h("input", { id: "c-sub", type: "date", value: draft.submitted_date }),
      units: h("input", { id: "c-units", type: "number", min: "1", step: "1", inputmode: "numeric", value: draft.units }),
      auth_id: h("input", { id: "c-auth", value: draft.auth_id, autocomplete: "off" }),
      modifier: h("input", { id: "c-mod", value: draft.modifier, autocomplete: "off" }),
      frequency_code: h("select", { id: "c-freq" },
        h("option", { value: "1", selected: draft.frequency_code === "1" }, "1 · New claim"),
        h("option", { value: "7", selected: draft.frequency_code === "7" }, "7 · Corrected claim")),
      original_claim_id: h("input", { id: "c-orig", value: draft.original_claim_id, autocomplete: "off" }),
      billed_amount: h("input", { id: "c-billed", type: "number", min: "0", step: "0.01", inputmode: "decimal", value: draft.billed_amount }),
    };
    inputs.billed_amount.addEventListener("input", () => { billedEdited = true; });
    const recalc = () => {
      if (billedEdited) return;
      const units = parseInt(inputs.units.value, 10);
      const rate = rates[inputs.service_code.value.trim()];
      if (units > 0 && rate) inputs.billed_amount.value = (units * rate).toFixed(2);
    };
    inputs.units.addEventListener("input", recalc);
    inputs.service_code.addEventListener("input", recalc);

    const field = (key, label, hint, wide) => h("div", { class: wide ? "field--wide" : null }, h("label", { for: inputs[key].id }, label), inputs[key], hint ? h("p", { class: "hint" }, hint) : null);

    const form = h("form", { novalidate: true, class: "dialog__inner" },
      h("div", { class: "dialog__head" },
        h("h2", { id: "claim-h" }, "Create claim"),
        h("p", null, visit
          ? `From visit ${visit.visit_id}: ${visit.caregiver_name}, ${fmtDateTime(visit.clock_in)} for ${fmtDuration(visit.minutes)}. Units and billed amount are worked out from the visit time. Change anything that is not right.`
          : "This claim is not tied to a recorded visit. If no verified visit exists, the Assistant will say so.")),
      h("datalist", { id: "payer-options" }, CONFIG.payer_examples.map((p) => h("option", { value: p }))),
      h("datalist", { id: "service-options" }, CONFIG.services.map((s) => h("option", { value: s.code }, s.label))),
      h("div", { class: "field-grid" },
        field("claim_id", "Claim ID"),
        field("agency_id", "Agency ID"),
        field("payer", "Payer", "Only PY01 (Northwind) is checked in this version."),
        field("patient_id", "Patient ID"),
        field("service_code", "Service code"),
        field("date_of_service", "Date of service"),
        field("submitted_date", "Submitted date"),
        field("units", "Units", "One unit is 15 minutes."),
        field("auth_id", "Authorization ID", draft.auth_id ? "Matched to this patient, service and date." : "Leave blank if there is no authorization."),
        field("modifier", "Modifier", "Optional."),
        field("frequency_code", "Frequency code"),
        field("original_claim_id", "Original claim ID", "Only for a corrected claim."),
        field("billed_amount", "Billed amount")
      ),
      errorBox, progress,
      h("div", { class: "form-actions" },
        h("button", { class: "btn btn--secondary", type: "button", onclick: () => dialog.close() }, "Cancel"),
        submit)
    );
    dialog.append(form);
    dialogHost.append(dialog);
    dialog.addEventListener("close", () => { dialog.remove(); if (opener && opener.isConnected) opener.focus(); });
    dialog.addEventListener("cancel", (e) => { if (submit.disabled) e.preventDefault(); });
    dialog.showModal();

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      errorBox.replaceChildren();
      const body = { visit_id: visit ? visit.visit_id : "" };
      for (const key of ["payer", "patient_id", "service_code", "date_of_service", "submitted_date", "units", "auth_id", "modifier", "frequency_code", "original_claim_id", "billed_amount"]) body[key] = inputs[key].value;
      submit.disabled = true;
      submit.replaceChildren(h("span", { class: "spinner", "aria-hidden": "true" }), "Checking…");
      progress.replaceChildren(h("p", { class: "form-note" }, "The Assistant is checking this claim. This usually takes about ten seconds."));
      try {
        const claim = await api(`/agencies/${encodeURIComponent(agencyState.agency)}/claims`, { method: "POST", body });
        dialog.close();
        agencyState.expandedClaim = claim.claim_id;
        agencyState.newClaim = claim.claim_id;
        announce(`Claim ${claim.claim_id}: ${claim.recommendation}.`);
        await loadAll();
        switchTab("claims");
        const item = document.getElementById(`item-${claim.claim_id}`);
        item?.scrollIntoView({ block: "center" });
        item?.querySelector("button")?.focus();
      } catch (err) {
        progress.replaceChildren();
        errorBox.replaceChildren(h("div", { class: "form-error", role: "alert" }, err.message));
        submit.disabled = false;
        submit.textContent = "Send to the Assistant";
      }
    });
  }

  // ----- claims checked -----

  function claimsPanel() {
    const head = h("div", { class: "panel-head" },
      h("div", null, h("h2", null, "Claims checked by the Assistant"),
        h("p", null, "Newest first. Open a claim to see what the Assistant found and how to fix it.")));
    if (!data.claims.length) return h("div", null, head, h("p", { class: "empty" }, "No claims yet. Create a claim from a visit and the Assistant's recommendation will appear here."));
    return h("div", null, head,
      h("ul", { class: "item-list" }, data.claims.map((c) =>
        expandableItem({
          id: `item-${c.claim_id}`, title: c.claim_id, badge: recommendationBadge(c.recommendation),
          button: ["See more", "See less"], expanded: agencyState.expandedClaim === c.claim_id,
          isNew: agencyState.newClaim === c.claim_id, body: () => claimDetail(c),
          onToggle: (open) => { agencyState.expandedClaim = open ? c.claim_id : null; },
        })
      ))
    );
  }

  function claimDetail(c) {
    const row = c.row;
    const tone = c.recommendation === "Reject" ? "risk" : c.recommendation === "Accept" ? "ok" : "review";
    const parts = [
      h("div", { class: `callout callout--${tone}` }, h("strong", null, c.recommendation + ". "), c.meaning),
    ];

    if (c.findings.length) {
      parts.push(h("section", null, h("h3", { class: "section-title" }, "What the Assistant found"),
        h("div", { class: "stack", style: "--gap:0.8rem" }, c.findings.map((f) =>
          h("div", { class: `finding finding--${f.relevant_to_payer ? "risk" : "review"}` },
            h("div", { class: "finding__title" },
              h("span", { class: "mono" }, f.code), h("span", null, f.meaning),
              h("span", { class: `badge badge--${f.relevant_to_payer ? "risk" : "review"}` }, f.relevant_to_payer ? "Will be denied by this payer" : "Peer check")),
            f.detail ? h("p", { class: "muted" }, f.detail) : null,
            h("p", { class: "fix" }, h("strong", null, "Suggested fix: "), f.fix))))));
    } else {
      parts.push(h("section", null, h("h3", { class: "section-title" }, "What the Assistant found"), h("p", null, "None of the denial rules were triggered.")));
    }

    if (row.ai_cleaned === 1 && row.clean_details) {
      parts.push(h("section", null, h("h3", { class: "section-title" }, "Formatting the Assistant cleaned"),
        h("ul", { style: "margin:0;padding-left:1.2rem" },
          row.clean_details.split(/\.\s*/).filter(Boolean).map((s) => h("li", null, s + ".")))));
    }

    // The processed row, with what was typed next to what the Assistant used.
    const claimColumns = ["claim_id", "agency_id", "payer", "patient_id", "service_code", "date_of_service", "submitted_date", "units", "auth_id", "modifier", "frequency_code", "original_claim_id", "billed_amount"];
    const asText = (key, v) => (key === "billed_amount" ? money(v) : show(v));
    const claimRows = claimColumns.map((key) => {
      const entered = c.submitted[key], now = row[key];
      const changed = String(entered ?? "") !== String(now ?? "");
      return h("tr", { class: changed ? "changed" : null },
        h("th", { scope: "row" }, key),
        h("td", null, changed ? [h("span", { class: "was" }, JSON.stringify(entered)), "→ ", h("span", null, JSON.stringify(now)), h("span", { class: "visually-hidden" }, " (changed by the Assistant)")] : asText(key, now)));
    });
    parts.push(h("section", null, h("h3", { class: "section-title" }, "Claim as processed"),
      row.ai_cleaned === 1 ? h("p", { class: "hint", style: "margin:-0.3rem 0 0.6rem" }, "Highlighted rows were changed by the Assistant: the value you typed is crossed out.") : null,
      h("div", { class: "table-scroll", role: "region", "aria-label": "Claim fields", tabindex: "0" },
        h("table", { class: "kv-table" }, h("tbody", null, claimRows)))));

    const checkRows = [
      ["clean_needed", row.clean_needed], ["ai_cleaned", row.ai_cleaned], ["clean_details", show(row.clean_details || null)],
      ...Object.keys(CONFIG.denial_codes).map((code) => [code, row[code], CONFIG.denial_codes[code]]),
      ["RDM", row.RDM, "Relevant denial codes triggered"], ["NRDM", row.NRDM, "Non-relevant denial codes triggered"], ["recommendation", row.recommendation],
    ].map(([key, value, note]) => {
      const flagged = /^D\d\d$/.test(key) && value === 1;
      return h("tr", { class: flagged ? "flag" : null },
        h("th", { scope: "row" }, key),
        h("td", null, String(value), note ? h("span", { class: "muted", style: flagged ? "color:inherit" : null }, ` · ${note}`) : null, flagged ? h("strong", null, " (triggered)") : null));
    });
    parts.push(h("section", null, h("h3", { class: "section-title" }, "Assistant checks"),
      h("div", { class: "table-scroll", role: "region", "aria-label": "Assistant checks", tabindex: "0" },
        h("table", { class: "kv-table" }, h("tbody", null, checkRows)))));
    return parts;
  }

  // ----- history -----

  function historyPanel() {
    const s = agencyState.history;
    const wrap = h("div");
    const list = h("div");
    const q = h("input", { id: "h-search", type: "search", value: s.query, placeholder: "For example C000123", autocomplete: "off" });
    const st = h("select", { id: "h-status" },
      [["all", "All"], ["paid", "Paid"], ["denied", "Denied"]].map(([v, l]) => h("option", { value: v, selected: s.status === v }, l)));
    const count = h("p", { class: "count", "aria-live": "polite" });

    function draw() {
      const query = s.query.trim().toLowerCase();
      const rows = data.history.filter((r) => (s.status === "all" || r.status === s.status) && (!query || r.claim_id.toLowerCase().includes(query)));
      count.textContent = `Showing ${Math.min(s.limit, rows.length)} of ${rows.length} claims`;
      if (!rows.length) { list.replaceChildren(h("p", { class: "empty" }, "No claims match.")); return; }
      list.replaceChildren(
        h("ul", { class: "item-list" }, rows.slice(0, s.limit).map((r) =>
          expandableItem({ id: `hist-${r.claim_id}`, title: r.claim_id, badge: statusBadge(r.status), button: ["See details", "Hide details"], body: () => historyDetail(r) }))),
        rows.length > s.limit ? h("p", { style: "text-align:center;margin-top:1.25rem" },
          h("button", { class: "btn btn--secondary", type: "button", onclick: () => { s.limit += 50; draw(); } }, "Show more claims")) : null
      );
    }
    q.addEventListener("input", debounce(() => { s.query = q.value; s.limit = 50; draw(); }, 120));
    st.addEventListener("change", () => { s.status = st.value; s.limit = 50; draw(); });

    wrap.append(
      h("div", { class: "panel-head" }, h("div", null, h("h2", null, "Claim history"),
        h("p", null, "Claims this agency has already sent, with the payer's decision."))),
      h("div", { class: "filters" },
        h("div", null, h("label", { for: "h-search" }, "Search by claim ID"), q),
        h("div", null, h("label", { for: "h-status" }, "Decision"), st),
        count),
      list
    );
    draw();
    return wrap;
  }

  function historyDetail(r) {
    const order = ["claim_id", "agency_id", "payer", "patient_id", "service_code", "date_of_service", "submitted_date", "units", "auth_id", "modifier", "frequency_code", "original_claim_id", "billed_amount", "status", "paid_amount", "denial_code", "remark"];
    const rows = order.map((key) => {
      let text = key === "billed_amount" || key === "paid_amount" ? money(r[key]) : show(r[key]);
      if (key === "denial_code" && r[key] && CONFIG.denial_codes[r[key]]) text = `${r[key]} · ${CONFIG.denial_codes[r[key]]}`;
      const flag = key === "denial_code" && r[key];
      return h("tr", { class: flag ? "flag" : null }, h("th", { scope: "row" }, key), h("td", null, text));
    });
    return h("div", { class: "table-scroll", role: "region", "aria-label": `Details for ${r.claim_id}`, tabindex: "0" },
      h("table", { class: "kv-table" }, h("tbody", null, rows)));
  }

  // Shared list item with a disclosure button.
  function expandableItem({ id, title, badge, button, body, expanded = false, isNew = false, onToggle }) {
    const bodyId = `${id}-body`;
    const bodyEl = h("div", { class: "item__body", id: bodyId, hidden: !expanded });
    const btn = h("button", { class: "btn btn--secondary btn--small", type: "button", "aria-expanded": String(expanded), "aria-controls": bodyId, "aria-label": `${expanded ? button[1] : button[0]} for claim ${title}` }, expanded ? button[1] : button[0]);
    let built = false;
    const fill = () => { if (!built) { bodyEl.append(...[].concat(body())); built = true; } };
    if (expanded) fill();
    btn.addEventListener("click", () => {
      const open = btn.getAttribute("aria-expanded") !== "true";
      if (open) fill();
      btn.setAttribute("aria-expanded", String(open));
      btn.textContent = open ? button[1] : button[0];
      btn.setAttribute("aria-label", `${btn.textContent} for claim ${title}`);
      bodyEl.hidden = !open;
      if (onToggle) onToggle(open);
    });
    return h("li", { class: `item${isNew ? " item--new" : ""}`, id },
      h("div", { class: "item__head" }, h("span", { class: "item__id mono" }, title), badge, h("span", { class: "item__meta" }), btn),
      bodyEl);
  }

  await loadAll();
}
