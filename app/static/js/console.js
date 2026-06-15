// Admin console: login, start a session, show the rotating QR, poll the
// live roster. Plain ES modules-free JS — no build step.

const $ = (id) => document.getElementById(id);

// --- tiny fetch helper (cookies carry the server-side session) ---
async function api(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || res.statusText), { data, status: res.status });
  return data;
}

function flash(el, text, kind = "info") {
  el.innerHTML = `<div class="message ${kind}">${text}</div>`;
}

// --- state + timers ---
let session = null;
let qrTimer = null;
let rosterTimer = null;
let countdownTimer = null;

// --- view switching ---
async function refreshAuth() {
  const { is_admin } = await api("GET", "/api/admin/me");
  $("loginCard").classList.toggle("hidden", is_admin);
  $("console").classList.toggle("hidden", !is_admin);
  $("adminStatus").textContent = is_admin ? "Signed in as admin" : "";
  return is_admin;
}

// --- QR rotation ---
async function rotateQR() {
  if (!session) return;
  try {
    const qr = await api("GET", `/api/sessions/${session.id}/qr`);
    $("qrBox").innerHTML = qr.svg;
    const link = $("scanLink");
    link.href = qr.scan_url;
    link.textContent = qr.scan_url;
    startCountdown(qr.expires_in);
    // Refresh a little before the token expires so the code is always live.
    qrTimer = setTimeout(rotateQR, Math.max(2, qr.expires_in - 1) * 1000);
  } catch (err) {
    // Session probably closed/expired — stop rotating.
    $("qrBox").innerHTML = `<span class="muted">${err.message}</span>`;
  }
}

function startCountdown(seconds) {
  clearInterval(countdownTimer);
  let left = seconds;
  const tick = () => {
    $("countdown").textContent = `QR refreshes in ${left}s`;
    left -= 1;
    if (left < 0) left = 0;
  };
  tick();
  countdownTimer = setInterval(tick, 1000);
}

// --- live roster ---
async function refreshRoster() {
  if (!session) return;
  try {
    const data = await api("GET", `/api/admin/sessions/${session.id}/attendance`);
    $("cPresent").textContent = data.present;
    $("cOut").textContent = data.checked_out;
    $("cTotal").textContent = data.total;
    $("sessStatus").className = "pill " + (data.session.is_open ? "open" : "closed");
    $("sessStatus").textContent = data.session.is_open ? "open" : "closed";

    const body = $("rosterBody");
    if (!data.roster.length) {
      body.innerHTML = `<tr><td colspan="4" class="empty">Waiting for the first scan…</td></tr>`;
      return;
    }
    body.innerHTML = data.roster
      .map((r) => {
        const inT = r.check_in_at ? new Date(r.check_in_at).toLocaleTimeString() : "—";
        const outT = r.check_out_at ? new Date(r.check_out_at).toLocaleTimeString() : "—";
        const pill = r.status === "checked_out" ? "out" : "in";
        return `<tr><td>${escapeHtml(r.user.name)}</td><td>${inT}</td><td>${outT}</td>
                <td><span class="pill ${pill}">${r.status.replace("_", " ")}</span></td></tr>`;
      })
      .join("");
  } catch (_) {
    /* transient; next tick retries */
  }
}

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// --- session lifecycle ---
function showActive() {
  $("createBlock").classList.add("hidden");
  $("activeBlock").classList.remove("hidden");
  $("sessTitle").textContent = session.title;
  rotateQR();
  refreshRoster();
  rosterTimer = setInterval(refreshRoster, 3000);
}

function stopTimers() {
  clearTimeout(qrTimer);
  clearInterval(rosterTimer);
  clearInterval(countdownTimer);
}

function resetToCreate() {
  stopTimers();
  session = null;
  $("activeBlock").classList.add("hidden");
  $("createBlock").classList.remove("hidden");
  $("rosterBody").innerHTML = `<tr><td colspan="4" class="empty">No session yet.</td></tr>`;
  ["cPresent", "cOut", "cTotal"].forEach((id) => ($(id).textContent = "0"));
}

// --- event wiring ---
$("loginBtn").addEventListener("click", async () => {
  try {
    await api("POST", "/api/admin/login", { password: $("adminPassword").value });
    await refreshAuth();
  } catch (err) {
    flash($("loginMsg"), err.message, "err");
  }
});

$("createBtn").addEventListener("click", async () => {
  const title = $("title").value.trim();
  const duration = parseInt($("duration").value, 10) || 60;
  if (!title) return flash($("sessionMsg"), "Title is required", "err");
  try {
    session = await api("POST", "/api/sessions", { title, duration_minutes: duration });
    $("sessionMsg").innerHTML = "";
    showActive();
  } catch (err) {
    flash($("sessionMsg"), err.message, "err");
  }
});

$("closeBtn").addEventListener("click", async () => {
  if (!session) return;
  await api("POST", `/api/sessions/${session.id}/close`);
  stopTimers();
  $("qrBox").innerHTML = `<span class="muted">Session closed.</span>`;
  $("countdown").textContent = "";
  refreshRoster();
});

$("newBtn").addEventListener("click", resetToCreate);

$("logoutLink").addEventListener("click", async (e) => {
  e.preventDefault();
  stopTimers();
  await api("POST", "/api/admin/logout");
  resetToCreate();
  await refreshAuth();
});

// --- boot ---
refreshAuth().catch((err) => flash($("loginMsg"), err.message, "err"));
