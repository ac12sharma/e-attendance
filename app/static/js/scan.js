// Scan page: read the signed token from the URL, let the attendee identify
// themselves once (stored in the server-side session), then check in / out.

const $ = (id) => document.getElementById(id);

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

function flash(text, kind) {
  $("scanMsg").innerHTML = `<div class="message ${kind}">${text}</div>`;
}

// Token is baked into the QR's URL.
const token = new URLSearchParams(location.search).get("token");

function showSignIn() {
  $("signInBlock").classList.remove("hidden");
  $("actionBlock").classList.add("hidden");
}

function showActions(user) {
  $("whoami").textContent = `${user.name} (${user.email})`;
  $("signInBlock").classList.add("hidden");
  $("actionBlock").classList.remove("hidden");
}

async function scan(eventType) {
  try {
    const res = await api("POST", "/api/attendance/scan", { token, event_type: eventType });
    flash(`✓ ${res.message} at ${new Date(res.event.scanned_at).toLocaleTimeString()}`, "ok");
  } catch (err) {
    flash(`✗ ${err.message}`, "err");
  }
}

// --- wiring ---
$("signInBtn").addEventListener("click", async () => {
  const name = $("name").value.trim();
  const email = $("email").value.trim();
  if (!name || !email) return flash("Name and email are required.", "err");
  try {
    const user = await api("POST", "/api/me", { name, email });
    showActions(user);
    flash(`Welcome, ${user.name}. Tap a button to record attendance.`, "info");
  } catch (err) {
    flash(err.message, "err");
  }
});

$("checkinBtn").addEventListener("click", () => scan("check_in"));
$("checkoutBtn").addEventListener("click", () => scan("check_out"));
$("switchBtn").addEventListener("click", async () => {
  await api("POST", "/api/me/logout");
  showSignIn();
  $("scanMsg").innerHTML = "";
});

// --- boot ---
(async () => {
  if (!token) {
    $("noToken").classList.remove("hidden");
    return;
  }
  try {
    const user = await api("GET", "/api/me"); // already signed in?
    showActions(user);
  } catch (_) {
    showSignIn();
  }
})();
