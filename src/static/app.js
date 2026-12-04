const API = "";
let currentUser = null;
let currentView = "dashboard";

async function api(path, options = {}) {
  const res = await fetch(API + path, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "Ошибка");
  return data;
}

function setUserbar() {
  const bar = document.getElementById("userbar");
  if (!currentUser) { bar.innerHTML = ""; return; }
  bar.innerHTML = `<span>${currentUser.username} (${currentUser.role})</span>
    <button onclick="logout()">Выйти</button>`;
}

async function loadMe() {
  try { currentUser = await api("/api/me"); }
  catch (e) { currentUser = null; }
  setUserbar();
}

async function login() {
  const username = document.getElementById("login-username").value;
  const password = document.getElementById("login-password").value;
  try {
    currentUser = await api("/api/login", { method: "POST", body: JSON.stringify({ username, password }) });
    setUserbar();
    render("dashboard");
  } catch (e) { showMsg("login-msg", e.message, true); }
}

async function register() {
  const username = document.getElementById("reg-username").value;
  const password = document.getElementById("reg-password").value;
  const email = document.getElementById("reg-email").value;
  try {
    await api("/api/register", { method: "POST", body: JSON.stringify({ username, password, email }) });
    showMsg("reg-msg", "Регистрация успешна, теперь войдите", false);
  } catch (e) { showMsg("reg-msg", e.message, true); }
}

async function logout() {
  await api("/api/logout", { method: "POST" });
  currentUser = null;
  setUserbar();
  render("login");
}

function showMsg(id, text, isError) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = text;
  el.className = isError ? "error" : "success";
}

function render(view) {
  currentView = view;
  const v = document.getElementById("view");
  if (!currentUser && view !== "login" && view !== "register") view = "login";
  if (view === "login") v.innerHTML = loginView();
  else if (view === "register") v.innerHTML = registerView();
  else if (view === "dashboard") { v.innerHTML = "<p>Загрузка...</p>"; loadDashboard(); }
  else if (view === "create") v.innerHTML = createView();
  else if (view === "ticket") v.innerHTML = "<p>Загрузка...</p>";
  else if (view === "notifications") { v.innerHTML = "<p>Загрузка...</p>"; loadNotifications(); }
  else if (view === "reports") { v.innerHTML = "<p>Загрузка...</p>"; loadReports(); }
}

function loginView() {
  return `<div class="card">
    <h2>Вход</h2>
    <input id="login-username" placeholder="Логин">
    <input id="login-password" type="password" placeholder="Пароль">
    <button class="primary" onclick="login()">Войти</button>
    <p class="meta">Демо: admin/admin, technician/technician, user/user</p>
    <p id="login-msg"></p>
    <p><a href="#" onclick="render('register');return false;">Регистрация</a></p>
  </div>`;
}

function registerView() {
  return `<div class="card">
    <h2>Регистрация</h2>
    <input id="reg-username" placeholder="Логин">
    <input id="reg-password" type="password" placeholder="Пароль">
    <input id="reg-email" placeholder="Email">
    <button class="primary" onclick="register()">Зарегистрироваться</button>
    <p id="reg-msg"></p>
    <p><a href="#" onclick="render('login');return false;">Вход</a></p>
  </div>`;
}

function createView() {
  return `<div class="card">
    <h2>Создать тикет</h2>
    <input id="t-title" placeholder="Заголовок">
    <textarea id="t-desc" rows="4" placeholder="Описание"></textarea>
    <select id="t-priority">
      <option value="low">Низкий</option>
      <option value="medium" selected>Средний</option>
      <option value="high">Высокий</option>
    </select>
    <input id="t-category" placeholder="Категория (Hardware, Software...)">
    <button class="primary" onclick="createTicket()">Отправить</button>
    <p id="create-msg"></p>
  </div>`;
}

async function createTicket() {
  const title = document.getElementById("t-title").value;
  const description = document.getElementById("t-desc").value;
  const priority = document.getElementById("t-priority").value;
  const category = document.getElementById("t-category").value;
  try {
    const r = await api("/api/tickets", { method: "POST", body: JSON.stringify({ title, description, priority, category }) });
    showMsg("create-msg", "Тикет #" + r.id + " создан", false);
    setTimeout(() => render("dashboard"), 800);
  } catch (e) { showMsg("create-msg", e.message, true); }
}

async function loadDashboard() {
  const v = document.getElementById("view");
  let tickets = [];
  try { tickets = await api("/api/tickets"); } catch (e) { v.innerHTML = "<p class='error'>" + e.message + "</p>"; return; }
  const statusFilter = window._statusFilter || "";
  const priorityFilter = window._priorityFilter || "";
  let filtered = tickets;
  if (statusFilter) filtered = filtered.filter(t => t.status === statusFilter);
  if (priorityFilter) filtered = filtered.filter(t => t.priority === priorityFilter);

  const isAdmin = currentUser.role === "admin";
  const isTech = currentUser.role === "technician";
  let html = `<div class="tabs">
    <button class="${currentView==='dashboard'?'active':''}" onclick="render('dashboard')">Тикеты</button>
    <button onclick="render('create')">Создать тикет</button>
    <button onclick="render('notifications')">Уведомления</button>
    ${isAdmin ? '<button onclick="render(\'reports\')">Отчёты</button>' : ''}
  </div>
  <div class="card">
    <div class="row">
      <select id="sf" onchange="window._statusFilter=this.value;render('dashboard')">
        <option value="">Все статусы</option>
        <option value="open">Открыт</option>
        <option value="in_progress">В работе</option>
        <option value="resolved">Решён</option>
        <option value="closed">Закрыт</option>
      </select>
      <select id="pf" onchange="window._priorityFilter=this.value;render('dashboard')">
        <option value="">Все приоритеты</option>
        <option value="low">Низкий</option>
        <option value="medium">Средний</option>
        <option value="high">Высокий</option>
      </select>
    </div>
  </div>`;
  if (filtered.length === 0) html += "<p>Тикетов нет.</p>";
  filtered.forEach(t => {
    html += `<div class="ticket">
      <div class="id">#${t.id} ${escapeHtml(t.title)}</div>
      <div class="meta">Статус: <span class="status ${t.status}">${statusLabel(t.status)}</span> | Приоритет: ${priorityLabel(t.priority)} | Автор: ${t.creator_name}</div>
      ${t.assignee_name ? `<div class="meta">Техник: ${t.assignee_name}</div>` : ""}
      <div style="margin-top:8px;"><button class="secondary" onclick="openTicket(${t.id})">Открыть</button></div>
    </div>`;
  });
  v.innerHTML = html;
  const sf = document.getElementById("sf"); if (sf) sf.value = statusFilter;
  const pf = document.getElementById("pf"); if (pf) pf.value = priorityFilter;
}

function statusLabel(s) {
  return { open: "Открыт", in_progress: "В работе", resolved: "Решён", closed: "Закрыт" }[s] || s;
}
function priorityLabel(p) {
  return { low: "Низкий", medium: "Средний", high: "Высокий" }[p] || p;
}
function escapeHtml(s) { return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

async function openTicket(id) {
  const v = document.getElementById("view");
  v.innerHTML = "<p>Загрузка...</p>";
  let t;
  try { t = await api("/api/tickets/" + id); }
  catch (e) { v.innerHTML = "<p class='error'>" + e.message + "</p>"; return; }
  const isTech = currentUser.role === "technician" || currentUser.role === "admin";
  const isOwner = currentUser.id === t.created_by;
  let html = `<div class="tabs">
    <button onclick="render('dashboard')">Назад</button>
  </div>
  <div class="card">
    <h2>#${t.id} ${escapeHtml(t.title)}</h2>
    <p>${escapeHtml(t.description || "")}</p>
    <p class="meta">Статус: <span class="status ${t.status}">${statusLabel(t.status)}</span> | Приоритет: ${priorityLabel(t.priority)} | Категория: ${escapeHtml(t.category || "-")}</p>
    <p class="meta">Автор: ${t.creator_name} ${t.assignee_name ? "| Техник: " + t.assignee_name : ""}</p>
    ${isTech ? `
      <div class="row" style="margin-top:10px;">
        <select id="new-status">
          <option value="open">Открыт</option>
          <option value="in_progress">В работе</option>
          <option value="resolved">Решён</option>
          <option value="closed">Закрыт</option>
        </select>
        <button class="primary" onclick="changeStatus(${t.id})">Изменить статус</button>
      </div>
      <div class="row" style="margin-top:10px;">
        <select id="assignee">
          <option value="">Выбрать техника</option>
        </select>
        <button class="secondary" onclick="assignTicket(${t.id})">Назначить</button>
      </div>` : ""}
    ${isOwner && t.status === "resolved" ? `<button class="primary" onclick="confirmClose(${t.id})">Подтвердить закрытие</button>` : ""}
  </div>
  <div class="card">
    <h3>Комментарии</h3>
    <div id="comments">${(t.comments || []).map(c => `<div class="comment"><strong>${escapeHtml(c.username)}</strong>: ${escapeHtml(c.text)} <span class="meta">${c.created_at}</span></div>`).join("")}</div>
    <textarea id="comment-text" rows="2" placeholder="Добавить комментарий"></textarea>
    <button class="primary" onclick="addComment(${t.id})">Отправить</button>
  </div>`;
  v.innerHTML = html;
  if (isTech) {
    try {
      const users = await api("/api/users");
      const sel = document.getElementById("assignee");
      users.filter(u => u.role === "technician" || u.role === "admin").forEach(u => {
        const opt = document.createElement("option");
        opt.value = u.id; opt.textContent = u.username; sel.appendChild(opt);
      });
      document.getElementById("new-status").value = t.status;
    } catch (e) {}
  }
}

async function changeStatus(id) {
  const status = document.getElementById("new-status").value;
  try { await api("/api/tickets/" + id + "/status", { method: "POST", body: JSON.stringify({ status }) }); openTicket(id); }
  catch (e) { alert(e.message); }
}
async function assignTicket(id) {
  const assignee = document.getElementById("assignee").value;
  try { await api("/api/tickets/" + id + "/assign", { method: "POST", body: JSON.stringify({ assigned_to: assignee ? parseInt(assignee) : null }) }); openTicket(id); }
  catch (e) { alert(e.message); }
}
async function confirmClose(id) {
  try { await api("/api/tickets/" + id + "/status", { method: "POST", body: JSON.stringify({ status: "closed" }) }); openTicket(id); }
  catch (e) { alert(e.message); }
}
async function addComment(id) {
  const text = document.getElementById("comment-text").value;
  try { await api("/api/tickets/" + id + "/comments", { method: "POST", body: JSON.stringify({ text }) }); openTicket(id); }
  catch (e) { alert(e.message); }
}

async function loadNotifications() {
  const v = document.getElementById("view");
  let items = [];
  try { items = await api("/api/notifications"); } catch (e) { v.innerHTML = "<p class='error'>" + e.message + "</p>"; return; }
  let html = `<div class="tabs">
    <button onclick="render('dashboard')">Тикеты</button>
    <button onclick="render('create')">Создать тикет</button>
    <button class="active" onclick="render('notifications')">Уведомления</button>
  </div>`;
  if (items.length === 0) html += "<p>Уведомлений нет.</p>";
  items.forEach(n => {
    html += `<div class="notif ${n.is_read ? '' : 'unread'}">
      ${escapeHtml(n.message)} <span class="meta">${n.created_at}</span>
      ${!n.is_read ? `<button class="secondary" onclick="markRead(${n.id})">Прочитано</button>` : ""}
    </div>`;
  });
  v.innerHTML = html;
}

async function markRead(id) {
  await api("/api/notifications/" + id + "/read", { method: "POST" });
  loadNotifications();
}

async function loadReports() {
  const v = document.getElementById("view");
  let r;
  try { r = await api("/api/reports"); } catch (e) { v.innerHTML = "<p class='error'>" + e.message + "</p>"; return; }
  let html = `<div class="tabs">
    <button onclick="render('dashboard')">Тикеты</button>
    <button onclick="render('create')">Создать тикет</button>
    <button onclick="render('notifications')">Уведомления</button>
    <button class="active" onclick="render('reports')">Отчёты</button>
  </div>
  <div class="card"><h2>Отчёты</h2>
    <p>Всего тикетов: ${r.total}</p>
    <h3>По статусам</h3>
    <ul>${r.by_status.map(x => `<li>${statusLabel(x.status)}: ${x.c}</li>`).join("")}</ul>
    <h3>По приоритетам</h3>
    <ul>${r.by_priority.map(x => `<li>${priorityLabel(x.priority)}: ${x.c}</li>`).join("")}</ul>
  </div>`;
  v.innerHTML = html;
}

(async () => {
  await loadMe();
  render(currentUser ? "dashboard" : "login");
})();
