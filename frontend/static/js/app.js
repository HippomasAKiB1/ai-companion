// ══════════════════════════════════════════════════════════════
//  Utopia — Stage 3  (Chat + Planner + Reminders)
// ══════════════════════════════════════════════════════════════

// ── Persistent identity ────────────────────────────────────────
function getOrCreateId(key, prefix) {
  let id = localStorage.getItem(key);
  if (!id) { id = prefix + Math.random().toString(36).slice(2,11); localStorage.setItem(key, id); }
  return id;
}
const state = {
  userId:    getOrCreateId('utopia_user_id',    'user_'),
  sessionId: getOrCreateId('utopia_session_id', 'session_'),
  isTyping:  false,
  taskFilter: 'all',
};

// ── DOM ────────────────────────────────────────────────────────
const messagesEl   = document.getElementById('messages');
const inputEl      = document.getElementById('messageInput');
const sendBtn      = document.getElementById('sendBtn');
const clearBtn     = document.getElementById('clearBtn');
const splash       = document.getElementById('splash');
const charDisplay  = document.getElementById('charDisplay');

// ══════════════════════════════════════════════════════════════
//  CANVAS BACKGROUND
// ══════════════════════════════════════════════════════════════
(function initCanvas() {
  const canvas = document.getElementById('bgCanvas');
  const ctx    = canvas.getContext('2d');
  let W, H, particles = [];

  function resize() { W = canvas.width = window.innerWidth; H = canvas.height = window.innerHeight; }

  function Particle() {
    this.reset = function() {
      this.x = Math.random()*W; this.y = Math.random()*H;
      this.vx = (Math.random()-0.5)*0.3; this.vy = (Math.random()-0.5)*0.3;
      this.r = Math.random()*1.5+0.3; this.a = Math.random()*0.5+0.1;
      const c = ['45,212,191','245,158,11','52,211,153'];
      this.color = c[Math.floor(Math.random()*c.length)];
      this.life = Math.random()*200+100; this.age = 0;
    };
    this.reset();
  }

  for (let i=0; i<80; i++) { const p=new Particle(); p.age=Math.random()*p.life; particles.push(p); }

  function draw() {
    ctx.clearRect(0,0,W,H);
    for (let i=0; i<particles.length; i++) {
      for (let j=i+1; j<particles.length; j++) {
        const dx=particles[i].x-particles[j].x, dy=particles[i].y-particles[j].y;
        const d=Math.sqrt(dx*dx+dy*dy);
        if (d<120) { ctx.beginPath(); ctx.strokeStyle=`rgba(45,212,191,${0.04*(1-d/120)})`; ctx.lineWidth=0.5; ctx.moveTo(particles[i].x,particles[i].y); ctx.lineTo(particles[j].x,particles[j].y); ctx.stroke(); }
      }
    }
    particles.forEach(p => {
      p.age++;
      if (p.age>p.life) p.reset();
      const fade=Math.min(p.age/30,1)*Math.min((p.life-p.age)/30,1);
      ctx.beginPath(); ctx.arc(p.x,p.y,p.r,0,Math.PI*2);
      ctx.fillStyle=`rgba(${p.color},${p.a*fade})`; ctx.fill();
      p.x+=p.vx; p.y+=p.vy;
      if(p.x<0)p.x=W; if(p.x>W)p.x=0; if(p.y<0)p.y=H; if(p.y>H)p.y=0;
    });
    requestAnimationFrame(draw);
  }
  window.addEventListener('resize', resize); resize(); draw();
})();

// ══════════════════════════════════════════════════════════════
//  VIEW SWITCHING
// ══════════════════════════════════════════════════════════════
function initViewSwitching() {
  document.querySelectorAll('.nav-pill').forEach(btn => {
    btn.addEventListener('click', () => {
      const view = btn.dataset.view;
      document.querySelectorAll('.nav-pill').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
      document.getElementById(`view-${view}`).classList.add('active');
      if (view === 'planner') loadTasks();
    });
  });
}

// ══════════════════════════════════════════════════════════════
//  CHAT
// ══════════════════════════════════════════════════════════════
function initChat() {
  sendBtn.addEventListener('click', handleSend);
  inputEl.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSend(); }
  });
  inputEl.addEventListener('input', () => {
    const len = inputEl.value.length;
    charDisplay.textContent = len > 0 ? len : '';
    sendBtn.disabled = len === 0 || state.isTyping;
    autoResize();
  });
  clearBtn.addEventListener('click', async () => {
    if (!confirm('Clear this conversation?')) return;
    await clearConversation();
    const ns = 'session_' + Math.random().toString(36).slice(2,11);
    state.sessionId = ns; localStorage.setItem('utopia_session_id', ns);
  });
  document.querySelectorAll('.prompt-card').forEach(btn => {
    btn.addEventListener('click', () => {
      inputEl.value = btn.dataset.prompt;
      inputEl.dispatchEvent(new Event('input'));
      handleSend();
    });
  });
  loadHistory();
}

function autoResize() {
  inputEl.style.height = 'auto';
  inputEl.style.height = Math.min(inputEl.scrollHeight, 180) + 'px';
}

async function handleSend() {
  const text = inputEl.value.trim();
  if (!text || state.isTyping) return;
  hideSplash();
  appendMessage('user', text);
  inputEl.value = ''; inputEl.style.height='auto'; charDisplay.textContent=''; sendBtn.disabled=true;
  const typingEl = appendTyping();
  state.isTyping = true;
  try {
    const reply = await sendMessage(text);
    typingEl.remove();
    appendMessage('utopia', reply);
    // Refresh planner if visible — AI may have created tasks
    if (document.getElementById('view-planner').classList.contains('active')) loadTasks();
  } catch(err) {
    typingEl.remove();
    appendMessage('utopia', `Something went wrong: ${err.message}`);
  } finally {
    state.isTyping = false;
    sendBtn.disabled = inputEl.value.trim().length === 0;
    scrollToBottom();
  }
}

async function sendMessage(text) {
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message: text, session_id: state.sessionId, user_id: state.userId }),
  });
  if (!res.ok) { const e=await res.json().catch(()=>({})); throw new Error(e.detail||`HTTP ${res.status}`); }
  return (await res.json()).reply;
}

function appendMessage(role, content) {
  const wrap   = document.createElement('div');
  wrap.className = `message ${role}`;
  const avatar = document.createElement('div');
  avatar.className = 'msg-avatar';
  avatar.innerHTML = role==='user'
    ? `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`
    : 'U';
  const body   = document.createElement('div'); body.className = 'msg-body';
  const bubble = document.createElement('div'); bubble.className = 'msg-bubble'; bubble.innerHTML = formatMessage(content);
  const meta   = document.createElement('div'); meta.className = 'msg-meta'; meta.textContent = formatTime(new Date());
  body.appendChild(bubble); body.appendChild(meta);
  wrap.appendChild(avatar); wrap.appendChild(body);
  messagesEl.appendChild(wrap); scrollToBottom(); return wrap;
}

function appendTyping() {
  const w = document.createElement('div');
  w.className = 'message utopia typing-indicator';
  w.innerHTML = `<div class="msg-avatar">U</div><div class="msg-body"><div class="msg-bubble"><div class="typing-dots"><span></span><span></span><span></span></div></div></div>`;
  messagesEl.appendChild(w); scrollToBottom(); return w;
}

function formatMessage(t) {
  return t
    .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
    .replace(/\*\*(.*?)\*\*/g,'<strong>$1</strong>')
    .replace(/\*(.*?)\*/g,'<em>$1</em>')
    .replace(/`(.*?)`/g,'<code>$1</code>')
    .replace(/^[-•]\s+(.+)$/gm,'<li>$1</li>')
    .replace(/(<li>[\s\S]*?<\/li>)/g,'<ul>$1</ul>')
    .replace(/\n\n/g,'</p><p>').replace(/\n/g,'<br/>');
}

function formatTime(d) { return d.toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}); }
function scrollToBottom() { messagesEl.scrollTop = messagesEl.scrollHeight; }
function hideSplash() { splash.classList.add('hidden'); }

async function loadHistory() {
  try {
    const res = await fetch(`/api/history/${state.sessionId}`);
    if (!res.ok) return;
    const data = await res.json();
    if (data.messages?.length > 0) {
      hideSplash();
      data.messages.forEach(m => appendMessage(m.role==='assistant'?'utopia':m.role, m.content));
    }
  } catch {}
}

async function clearConversation() {
  try {
    await fetch('/api/clear', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({session_id:state.sessionId}) });
    messagesEl.innerHTML=''; splash.classList.remove('hidden');
  } catch(e) { console.error(e); }
}

// ══════════════════════════════════════════════════════════════
//  PLANNER — TASKS
// ══════════════════════════════════════════════════════════════
function initPlanner() {
  // Date header
  document.getElementById('plannerDate').textContent = new Date().toLocaleDateString('en-US',{weekday:'long',year:'numeric',month:'long',day:'numeric'});

  // Add task toggle
  document.getElementById('addTaskBtn').addEventListener('click', () => {
    document.getElementById('taskForm').classList.remove('hidden');
    document.getElementById('taskTitle').focus();
  });
  document.getElementById('cancelTaskBtn').addEventListener('click', () => {
    document.getElementById('taskForm').classList.add('hidden');
    document.getElementById('taskTitle').value = '';
  });
  document.getElementById('saveTaskBtn').addEventListener('click', saveTask);
  document.getElementById('taskTitle').addEventListener('keydown', e => { if(e.key==='Enter') saveTask(); });

  // Filter tabs
  document.querySelectorAll('.filter-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.filter-tab').forEach(t=>t.classList.remove('active'));
      tab.classList.add('active');
      state.taskFilter = tab.dataset.filter;
      renderTasks(window._allTasks || []);
    });
  });

  // Reminders
  document.getElementById('addReminderBtn').addEventListener('click', () => {
    document.getElementById('reminderForm').classList.remove('hidden');
    document.getElementById('reminderTitle').focus();
  });
  document.getElementById('cancelReminderBtn').addEventListener('click', () => {
    document.getElementById('reminderForm').classList.add('hidden');
  });
  document.getElementById('saveReminderBtn').addEventListener('click', saveReminder);
}

async function loadTasks() {
  try {
    const [taskRes, remRes] = await Promise.all([
      fetch(`/api/tasks/${state.userId}`),
      fetch(`/api/reminders/${state.userId}`),
    ]);
    const taskData = await taskRes.json();
    const remData  = await remRes.json();
    window._allTasks = taskData.tasks || [];
    renderTasks(window._allTasks);
    renderReminders(remData.reminders || []);
    updateStats(window._allTasks);
  } catch(e) { console.error('loadTasks error', e); }
}

function updateStats(tasks) {
  document.getElementById('statPending').textContent = tasks.filter(t=>t.status==='pending').length;
  document.getElementById('statHigh').textContent    = tasks.filter(t=>t.priority==='high'&&t.status==='pending').length;
  document.getElementById('statDone').textContent    = tasks.filter(t=>t.status==='completed').length;
}

function renderTasks(tasks) {
  const list = document.getElementById('taskList');
  let filtered = tasks;
  if (state.taskFilter === 'pending')   filtered = tasks.filter(t=>t.status==='pending');
  if (state.taskFilter === 'high')      filtered = tasks.filter(t=>t.priority==='high'&&t.status==='pending');
  if (state.taskFilter === 'completed') filtered = tasks.filter(t=>t.status==='completed');

  if (!filtered.length) {
    list.innerHTML = `<div class="empty-tasks"><p>No tasks here.</p></div>`;
    return;
  }

  list.innerHTML = filtered.map(t => `
    <div class="task-item ${t.status==='completed'?'completed':''}" data-id="${t.id}">
      <button class="task-check ${t.status==='completed'?'done':''}" onclick="toggleTask(${t.id},'${t.status}')"></button>
      <div class="task-item-body">
        <div class="task-item-title">${escHtml(t.title)}</div>
        <div class="task-item-meta">
          <span class="task-priority priority-${t.priority}">${t.priority}</span>
          ${t.due_date ? `<span>Due ${t.due_date}</span>` : ''}
        </div>
      </div>
      <button class="task-del-btn" onclick="removeTask(${t.id})" title="Delete">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6L6 18M6 6l12 12"/></svg>
      </button>
    </div>
  `).join('');
}

function renderReminders(reminders) {
  const list = document.getElementById('reminderList');
  if (!reminders.length) { list.innerHTML='<p class="empty-sub">No upcoming reminders.</p>'; return; }
  list.innerHTML = reminders.map(r => `
    <div class="reminder-item">
      <span class="reminder-icon">◷</span>
      <div class="reminder-body">
        <div class="reminder-title">${escHtml(r.title)}</div>
        <div class="reminder-time">${formatRemindTime(r.remind_at)}</div>
      </div>
      <button class="task-del-btn" onclick="removeReminder(${r.id})">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6L6 18M6 6l12 12"/></svg>
      </button>
    </div>
  `).join('');
}

function formatRemindTime(iso) {
  try { return new Date(iso).toLocaleString([],{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}); }
  catch { return iso; }
}

async function saveTask() {
  const title = document.getElementById('taskTitle').value.trim();
  if (!title) return;
  const priority = document.getElementById('taskPriority').value;
  const due_date = document.getElementById('taskDue').value || null;
  try {
    await fetch('/api/tasks', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ title, priority, due_date, user_id: state.userId }),
    });
    document.getElementById('taskTitle').value = '';
    document.getElementById('taskDue').value = '';
    document.getElementById('taskForm').classList.add('hidden');
    await loadTasks();
  } catch(e) { console.error(e); }
}

async function toggleTask(id, currentStatus) {
  if (currentStatus === 'completed') {
    await fetch(`/api/tasks/${id}`, { method:'PATCH', headers:{'Content-Type':'application/json'}, body:JSON.stringify({status:'pending'}) });
  } else {
    await fetch(`/api/tasks/${id}/complete`, { method:'POST' });
  }
  await loadTasks();
}

async function removeTask(id) {
  await fetch(`/api/tasks/${id}`, { method:'DELETE' });
  await loadTasks();
}

async function saveReminder() {
  const title     = document.getElementById('reminderTitle').value.trim();
  const remind_at = document.getElementById('reminderTime').value;
  if (!title || !remind_at) return;
  try {
    await fetch('/api/reminders', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ title, remind_at, user_id: state.userId }),
    });
    document.getElementById('reminderTitle').value = '';
    document.getElementById('reminderTime').value = '';
    document.getElementById('reminderForm').classList.add('hidden');
    await loadTasks();
  } catch(e) { console.error(e); }
}

async function removeReminder(id) {
  await fetch(`/api/reminders/${id}`, { method:'DELETE' });
  await loadTasks();
}

function escHtml(s) { return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }

// ══════════════════════════════════════════════════════════════
//  INIT
// ══════════════════════════════════════════════════════════════
function init() {
  initViewSwitching();
  initChat();
  initPlanner();
}

init();