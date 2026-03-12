// ══════════════════════════════════════════════════════════════
//  Utopia — Stage 3+  AI Life Planner
//  Chat + Live Reminders + Focus Mode + AI Day Builder
// ══════════════════════════════════════════════════════════════

// ── Persistent identity ───────────────────────────────────────
function getOrCreateId(key, prefix) {
  let id = localStorage.getItem(key);
  if (!id) { id = prefix + Math.random().toString(36).slice(2,11); localStorage.setItem(key, id); }
  return id;
}
const state = {
  userId:        getOrCreateId('utopia_user_id',    'user_'),
  sessionId:     getOrCreateId('utopia_session_id', 'session_'),
  isTyping:      false,
  taskFilter:    'all',
  focusActive:   false,
  focusSessionId: null,
  focusStart:    null,
  focusInterval: null,
  activeReminderId: null,
};

// ── DOM ───────────────────────────────────────────────────────
const messagesEl  = document.getElementById('messages');
const inputEl     = document.getElementById('messageInput');
const sendBtn     = document.getElementById('sendBtn');
const clearBtn    = document.getElementById('clearBtn');
const splash      = document.getElementById('splash');
const charDisplay = document.getElementById('charDisplay');

// ══════════════════════════════════════════════════════════════
//  CANVAS BACKGROUND
// ══════════════════════════════════════════════════════════════
(function initCanvas() {
  const canvas = document.getElementById('bgCanvas');
  const ctx = canvas.getContext('2d');
  let W, H, particles = [];
  function resize() { W = canvas.width = window.innerWidth; H = canvas.height = window.innerHeight; }
  function Particle() {
    this.reset = function() {
      this.x=Math.random()*W; this.y=Math.random()*H;
      this.vx=(Math.random()-0.5)*0.3; this.vy=(Math.random()-0.5)*0.3;
      this.r=Math.random()*1.5+0.3; this.a=Math.random()*0.5+0.1;
      const c=['45,212,191','245,158,11','52,211,153'];
      this.color=c[Math.floor(Math.random()*c.length)];
      this.life=Math.random()*200+100; this.age=0;
    }; this.reset();
  }
  for (let i=0;i<80;i++){const p=new Particle();p.age=Math.random()*p.life;particles.push(p);}
  function draw() {
    ctx.clearRect(0,0,W,H);
    for(let i=0;i<particles.length;i++) for(let j=i+1;j<particles.length;j++){
      const dx=particles[i].x-particles[j].x,dy=particles[i].y-particles[j].y,d=Math.sqrt(dx*dx+dy*dy);
      if(d<120){ctx.beginPath();ctx.strokeStyle=`rgba(45,212,191,${0.04*(1-d/120)})`;ctx.lineWidth=0.5;ctx.moveTo(particles[i].x,particles[i].y);ctx.lineTo(particles[j].x,particles[j].y);ctx.stroke();}
    }
    particles.forEach(p=>{
      p.age++; if(p.age>p.life)p.reset();
      const fade=Math.min(p.age/30,1)*Math.min((p.life-p.age)/30,1);
      ctx.beginPath();ctx.arc(p.x,p.y,p.r,0,Math.PI*2);ctx.fillStyle=`rgba(${p.color},${p.a*fade})`;ctx.fill();
      p.x+=p.vx;p.y+=p.vy;
      if(p.x<0)p.x=W;if(p.x>W)p.x=0;if(p.y<0)p.y=H;if(p.y>H)p.y=0;
    });
    requestAnimationFrame(draw);
  }
  window.addEventListener('resize',resize); resize(); draw();
})();

// ══════════════════════════════════════════════════════════════
//  VIEW SWITCHING
// ══════════════════════════════════════════════════════════════
function initViews() {
  document.querySelectorAll('.nav-pill').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.nav-pill').forEach(b=>b.classList.remove('active'));
      btn.classList.add('active');
      document.querySelectorAll('.view').forEach(v=>v.classList.remove('active'));
      document.getElementById(`view-${btn.dataset.view}`).classList.add('active');
      if (btn.dataset.view === 'planner') loadPlanner();
    });
  });
}

// ══════════════════════════════════════════════════════════════
//  LIVE REMINDER POLLING
// ══════════════════════════════════════════════════════════════
function startReminderPolling() {
  checkDueReminders();
  setInterval(checkDueReminders, 15000); // every 15 seconds
}

async function checkDueReminders() {
  try {
    // Fetch ALL pending reminders and check locally using browser's local time
    const res  = await fetch(`/api/user-reminders/${state.userId}`);
    const data = await res.json();
    if (!data.reminders) return;

    const now     = new Date();
    const pending = data.reminders.filter(r => r.status === 'pending');

    for (const reminder of pending) {
      // remind_at is stored as "2024-01-01T16:35" (local time from datetime-local input)
      const due = new Date(reminder.remind_at);
      const diffMs = now - due; // positive = overdue

      // Fire if overdue by 0–3 minutes and not already shown
      if (diffMs >= 0 && diffMs <= 3 * 60 * 1000) {
        if (state.activeReminderId !== reminder.id) {
          showReminderAlert(reminder);
          return; // show one at a time
        }
      }
    }
  } catch (e) {
    console.error('[reminder poll]', e);
  }
}

function showReminderAlert(reminder) {
  state.activeReminderId = reminder.id;
  const alert   = document.getElementById('reminderAlert');
  const isHard  = reminder.type === 'hard';

  document.getElementById('alertIcon').textContent  = isHard ? '🚨' : '🔔';
  document.getElementById('alertLabel').textContent = isHard ? 'Urgent Reminder' : 'Reminder';
  document.getElementById('alertTitle').textContent = reminder.title;

  alert.className = `reminder-alert ${isHard ? 'hard' : ''}`;

  // Play sound
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain); gain.connect(ctx.destination);
    osc.frequency.value = isHard ? 880 : 520;
    gain.gain.setValueAtTime(0.3, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + (isHard ? 1.5 : 0.8));
    osc.start(); osc.stop(ctx.currentTime + (isHard ? 1.5 : 0.8));
    if (isHard) {
      setTimeout(() => { const o2=ctx.createOscillator();const g2=ctx.createGain();o2.connect(g2);g2.connect(ctx.destination);o2.frequency.value=1100;g2.gain.setValueAtTime(0.3,ctx.currentTime);g2.gain.exponentialRampToValueAtTime(0.001,ctx.currentTime+1);o2.start();o2.stop(ctx.currentTime+1); }, 600);
    }
  } catch {}

  // Browser notification
  if (Notification.permission === 'granted') {
    new Notification('Utopia Reminder', { body: reminder.title, icon: '/static/favicon.ico' });
  }
}

document.getElementById('alertDismiss').addEventListener('click', async () => {
  if (state.activeReminderId) {
    await fetch(`/api/reminders/${state.activeReminderId}/dismiss`, { method: 'POST' });
    state.activeReminderId = null;
  }
  document.getElementById('reminderAlert').classList.add('hidden');
  loadPlanner();
});

document.getElementById('alertSnooze').addEventListener('click', async () => {
  if (state.activeReminderId) {
    const titleEl = document.getElementById('alertTitle').textContent;
    // Use local time for snooze (not UTC) so comparison works correctly
    const snoozeDate = new Date(Date.now() + 5 * 60 * 1000);
    const pad = n => String(n).padStart(2, '0');
    const snoozeTime = `${snoozeDate.getFullYear()}-${pad(snoozeDate.getMonth()+1)}-${pad(snoozeDate.getDate())}T${pad(snoozeDate.getHours())}:${pad(snoozeDate.getMinutes())}`;
    await fetch(`/api/reminders/${state.activeReminderId}/dismiss`, { method: 'POST' });
    await fetch('/api/reminders', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: titleEl, remind_at: snoozeTime, type: 'soft', user_id: state.userId }),
    });
    state.activeReminderId = null;
  }
  document.getElementById('reminderAlert').classList.add('hidden');
  loadPlanner();
});

// ══════════════════════════════════════════════════════════════
//  FOCUS MODE
// ══════════════════════════════════════════════════════════════
function startFocusMode(taskTitle, taskId = null) {
  state.focusActive    = true;
  state.focusStart     = Date.now();
  document.getElementById('focusTask').textContent = taskTitle;
  document.getElementById('focusOverlay').classList.remove('hidden');

  // Start API session
  fetch('/api/focus/start', {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({ task_title: taskTitle, task_id: taskId, user_id: state.userId }),
  }).then(r=>r.json()).then(d=>{ state.focusSessionId = d.id; }).catch(()=>{});

  // Tick timer
  const FOCUS_MINS = 25; // pomodoro default
  state.focusInterval = setInterval(() => {
    const elapsed = Math.floor((Date.now() - state.focusStart) / 1000);
    const mins    = Math.floor(elapsed / 60);
    const secs    = elapsed % 60;
    document.getElementById('focusTimer').textContent =
      `${String(mins).padStart(2,'0')}:${String(secs).padStart(2,'0')}`;

    // Ring progress
    const progress  = Math.min(elapsed / (FOCUS_MINS * 60), 1);
    const dashOffset = 565 * (1 - progress);
    document.getElementById('focusRingCircle').style.strokeDashoffset = dashOffset;

    // Motivational messages
    const msgs = ['Stay locked in. You\'ve got this.','Deep work in progress…','Every minute counts.','You\'re in the zone.','Keep going — almost there!'];
    if (elapsed % 60 === 0 && elapsed > 0) {
      document.getElementById('focusSub').textContent = msgs[Math.floor(Math.random()*msgs.length)];
    }

    // Auto-complete at 25min
    if (elapsed >= FOCUS_MINS * 60) endFocusMode(true);
  }, 1000);
}

function endFocusMode(completed = true) {
  if (!state.focusActive) return;
  clearInterval(state.focusInterval);
  state.focusActive = false;
  document.getElementById('focusOverlay').classList.add('hidden');

  if (state.focusSessionId) {
    fetch(`/api/focus/${state.focusSessionId}/end?completed=${completed}`, { method: 'POST' }).catch(()=>{});
    state.focusSessionId = null;
  }

  // Toast notification
  if (completed) showToast('Focus session complete! Great work. 🎉', 'teal');
}

document.getElementById('focusEndBtn').addEventListener('click', () => endFocusMode(false));

// ══════════════════════════════════════════════════════════════
//  TOAST
// ══════════════════════════════════════════════════════════════
function showToast(msg, color = 'teal') {
  const t = document.createElement('div');
  t.style.cssText = `position:fixed;bottom:6rem;left:50%;transform:translateX(-50%);background:var(--surface);border:1px solid rgba(${color==='teal'?'45,212,191':'248,113,113'},0.3);color:var(--text);padding:0.65rem 1.2rem;border-radius:100px;font-size:0.82rem;font-family:var(--sans);z-index:999;animation:fadeUp 0.3s ease;box-shadow:0 8px 30px rgba(0,0,0,0.4);backdrop-filter:blur(20px)`;
  t.textContent = msg;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 3000);
}

// ══════════════════════════════════════════════════════════════
//  CHAT
// ══════════════════════════════════════════════════════════════
function initChat() {
  sendBtn.addEventListener('click', handleSend);
  inputEl.addEventListener('keydown', e => { if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();handleSend();} });
  inputEl.addEventListener('input', () => {
    const len = inputEl.value.length;
    charDisplay.textContent = len > 0 ? len : '';
    sendBtn.disabled = len===0||state.isTyping;
    autoResize();
  });
  clearBtn.addEventListener('click', async () => {
    if (!confirm('Clear this conversation?')) return;
    await clearConversation();
    const ns='session_'+Math.random().toString(36).slice(2,11);
    state.sessionId=ns; localStorage.setItem('utopia_session_id',ns);
  });
  document.querySelectorAll('.prompt-card').forEach(btn => {
    btn.addEventListener('click', () => {
      inputEl.value=btn.dataset.prompt; inputEl.dispatchEvent(new Event('input')); handleSend();
    });
  });
  loadHistory();
  requestNotificationPermission();
}

function requestNotificationPermission() {
  if ('Notification' in window && Notification.permission === 'default') {
    Notification.requestPermission();
  }
}

function autoResize() { inputEl.style.height='auto'; inputEl.style.height=Math.min(inputEl.scrollHeight,180)+'px'; }

async function handleSend() {
  const text = inputEl.value.trim();
  if (!text||state.isTyping) return;
  hideSplash();
  appendMessage('user', text);
  inputEl.value=''; inputEl.style.height='auto'; charDisplay.textContent=''; sendBtn.disabled=true;
  const typingEl=appendTyping(); state.isTyping=true;
  try {
    const reply = await sendMessage(text);
    typingEl.remove();
    appendMessage('utopia', reply);
    // Parse AI schedule response
    tryParseSchedule(reply);
    // Refresh planner if visible
    if (document.getElementById('view-planner').classList.contains('active')) loadPlanner();
  } catch(err) {
    typingEl.remove();
    appendMessage('utopia', `Something went wrong: ${err.message}`);
  } finally {
    state.isTyping=false; sendBtn.disabled=inputEl.value.trim().length===0; scrollToBottom();
  }
}

async function sendMessage(text) {
  const res = await fetch('/api/chat', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({message:text, session_id:state.sessionId, user_id:state.userId}),
  });
  if(!res.ok){const e=await res.json().catch(()=>({}));throw new Error(e.detail||`HTTP ${res.status}`);}
  return (await res.json()).reply;
}

// Parse AI-generated schedule from chat response
async function tryParseSchedule(text) {
  try {
    // Match JSON even if wrapped in backticks or code fences
    const cleaned = text
      .replace(/```json\s*/gi, '')
      .replace(/```\s*/g, '')
      .trim();

    // Try to find {"schedule":[...]} anywhere in the text
    const match = cleaned.match(/\{\s*"schedule"\s*:\s*\[[\s\S]*?\]\s*\}/);
    if (!match) return false;

    const data = JSON.parse(match[0]);
    if (!data.schedule || !data.schedule.length) return false;

    const today = new Date().toISOString().slice(0,10);
    const res = await fetch('/api/schedule/bulk', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ blocks: data.schedule, date: today, user_id: state.userId }),
    });
    return res.ok;
  } catch (e) {
    console.error('[tryParseSchedule]', e);
    return false;
  }
}

function appendMessage(role, content) {
  const wrap=document.createElement('div'); wrap.className=`message ${role}`;
  const avatar=document.createElement('div'); avatar.className='msg-avatar';
  avatar.innerHTML=role==='user'
    ?`<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`:'U';
  const body=document.createElement('div'); body.className='msg-body';
  const bubble=document.createElement('div'); bubble.className='msg-bubble'; bubble.innerHTML=formatMessage(content);
  const meta=document.createElement('div'); meta.className='msg-meta'; meta.textContent=formatTime(new Date());
  body.appendChild(bubble); body.appendChild(meta); wrap.appendChild(avatar); wrap.appendChild(body);
  messagesEl.appendChild(wrap); scrollToBottom(); return wrap;
}

function appendTyping() {
  const w=document.createElement('div'); w.className='message utopia typing-indicator';
  w.innerHTML=`<div class="msg-avatar">U</div><div class="msg-body"><div class="msg-bubble"><div class="typing-dots"><span></span><span></span><span></span></div></div></div>`;
  messagesEl.appendChild(w); scrollToBottom(); return w;
}

function formatMessage(t) {
  // Hide raw JSON schedule blocks from display
  t = t.replace(/\{"schedule":\s*\[[\s\S]*?\]\}/g, '');
  return t
    .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
    .replace(/\*\*(.*?)\*\*/g,'<strong>$1</strong>')
    .replace(/\*(.*?)\*/g,'<em>$1</em>')
    .replace(/`(.*?)`/g,'<code>$1</code>')
    .replace(/^[-•]\s+(.+)$/gm,'<li>$1</li>')
    .replace(/(<li>[\s\S]*?<\/li>)/g,'<ul>$1</ul>')
    .replace(/\n\n/g,'</p><p>').replace(/\n/g,'<br/>').trim();
}

function formatTime(d){return d.toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'});}
function scrollToBottom(){messagesEl.scrollTop=messagesEl.scrollHeight;}
function hideSplash(){splash.classList.add('hidden');}

async function loadHistory() {
  try {
    const res=await fetch(`/api/history/${state.sessionId}`); if(!res.ok) return;
    const data=await res.json();
    if(data.messages?.length>0){hideSplash();data.messages.forEach(m=>appendMessage(m.role==='assistant'?'utopia':m.role,m.content));}
  } catch {}
}

async function clearConversation() {
  try {
    await fetch('/api/clear',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({session_id:state.sessionId})});
    messagesEl.innerHTML=''; splash.classList.remove('hidden');
  } catch {}
}

// ══════════════════════════════════════════════════════════════
//  PLANNER
// ══════════════════════════════════════════════════════════════
function initPlanner() {
  document.getElementById('plannerDate').textContent =
    new Date().toLocaleDateString('en-US',{weekday:'long',year:'numeric',month:'long',day:'numeric'});

  // Task form
  document.getElementById('addTaskBtn').addEventListener('click', ()=>{
    document.getElementById('taskForm').classList.remove('hidden');
    document.getElementById('taskTitle').focus();
  });
  document.getElementById('cancelTaskBtn').addEventListener('click', ()=>{
    document.getElementById('taskForm').classList.add('hidden');
  });
  document.getElementById('saveTaskBtn').addEventListener('click', saveTask);
  document.getElementById('taskTitle').addEventListener('keydown', e=>{if(e.key==='Enter')saveTask();});

  // AI Day Builder
  document.getElementById('buildDayBtn').addEventListener('click', buildDayWithAI);

  // Filter tabs
  document.querySelectorAll('.filter-tab').forEach(tab=>{
    tab.addEventListener('click', ()=>{
      document.querySelectorAll('.filter-tab').forEach(t=>t.classList.remove('active'));
      tab.classList.add('active'); state.taskFilter=tab.dataset.filter;
      renderTasks(window._allTasks||[]);
    });
  });

  // Schedule clear
  document.getElementById('clearScheduleBtn').addEventListener('click', async ()=>{
    const today=new Date().toISOString().slice(0,10);
    await fetch(`/api/user-schedule/${state.userId}/${today}`,{method:'DELETE'});
    loadPlanner();
  });

  // Reminders
  document.getElementById('addReminderBtn').addEventListener('click',()=>{
    document.getElementById('reminderForm').classList.remove('hidden');
    document.getElementById('reminderTitle').focus();
  });
  document.getElementById('cancelReminderBtn').addEventListener('click',()=>{
    document.getElementById('reminderForm').classList.add('hidden');
  });
  document.getElementById('saveReminderBtn').addEventListener('click', saveReminder);
}

async function buildDayWithAI() {
  const tasks = (window._allTasks||[]).filter(t=>t.status==='pending');
  if (!tasks.length) { showToast('Add some tasks first!', 'amber'); return; }

  const btn  = document.getElementById('buildDayBtn');
  const orig = btn.textContent;
  btn.textContent = '⟳ Building…';
  btn.disabled    = true;

  try {
    const res = await fetch('/api/build-day', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ user_id: state.userId }),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }

    const data = await res.json();
    showToast(`Day scheduled! ${data.blocks.length} blocks from 8:00 AM ✦`, 'teal');
    await loadPlanner();
  } catch (e) {
    showToast('Failed to build schedule: ' + e.message, 'red');
  } finally {
    btn.textContent = orig;
    btn.disabled    = false;
  }
}

async function loadPlanner() {
  try {
    const today = new Date().toISOString().slice(0,10);
    const [taskRes, remRes, schedRes] = await Promise.all([
      fetch(`/api/user-tasks/${state.userId}`),
      fetch(`/api/user-reminders/${state.userId}`),
      fetch(`/api/user-schedule/${state.userId}/${today}`),
    ]);
    const taskData  = await taskRes.json();
    const remData   = await remRes.json();
    const schedData = await schedRes.json();
    window._allTasks = taskData.tasks||[];
    renderTasks(window._allTasks);
    renderReminders(remData.reminders||[]);
    renderTimeline(schedData.blocks||[]);
    updateStats(window._allTasks);
  } catch(e){console.error(e);}
}

function updateStats(tasks) {
  document.getElementById('statPending').textContent = tasks.filter(t=>t.status==='pending').length;
  document.getElementById('statHigh').textContent    = tasks.filter(t=>t.priority==='high'&&t.status==='pending').length;
  document.getElementById('statDone').textContent    = tasks.filter(t=>t.status==='completed').length;
}

function renderTasks(tasks) {
  const list = document.getElementById('taskList');
  let filtered = tasks;
  if(state.taskFilter==='pending')   filtered=tasks.filter(t=>t.status==='pending');
  if(state.taskFilter==='high')      filtered=tasks.filter(t=>t.priority==='high'&&t.status==='pending');
  if(state.taskFilter==='completed') filtered=tasks.filter(t=>t.status==='completed');
  if(!filtered.length){list.innerHTML=`<div class="empty-tasks"><p>No tasks here.</p></div>`;return;}
  list.innerHTML = filtered.map(t=>`
    <div class="task-item ${t.status==='completed'?'completed':''}" data-id="${t.id}">
      <button class="task-check ${t.status==='completed'?'done':''}" onclick="toggleTask(${t.id},'${t.status}')"></button>
      <div class="task-item-body">
        <div class="task-item-title">${escHtml(t.title)}</div>
        <div class="task-item-meta">
          <span class="task-priority priority-${t.priority}">${t.priority}</span>
          ${t.due_date?`<span>Due ${t.due_date}</span>`:''}
          ${t.est_minutes?`<span>~${t.est_minutes}m</span>`:''}
          ${t.energy&&t.energy!=='any'?`<span>${t.energy}</span>`:''}
        </div>
      </div>
      <div class="task-actions">
        ${t.status!=='completed'?`<button class="task-focus-btn" onclick="startFocusMode('${escHtml(t.title).replace(/'/g,"\\'")}', ${t.id})" title="Start focus session">◎</button>`:''}
        <button class="task-del-btn" onclick="removeTask(${t.id})" title="Delete">
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M18 6L6 18M6 6l12 12"/></svg>
        </button>
      </div>
    </div>`).join('');
}

function renderTimeline(blocks) {
  const el = document.getElementById('timeline');
  if (!blocks.length) { el.innerHTML=`<div class="timeline-empty"><p>No schedule yet.</p><p style="font-size:0.75rem;margin-top:0.3rem;color:var(--text-3)">Click "✦ Build Day" to generate one.</p></div>`; return; }
  el.innerHTML = blocks.map(b=>`
    <div class="timeline-block ${b.block_type}">
      <div class="block-time">${b.start_time} – ${b.end_time}</div>
      <div>
        <div class="block-title">${escHtml(b.title)}</div>
        <div class="block-type-pill">${b.block_type}</div>
      </div>
    </div>`).join('');
}

function renderReminders(reminders) {
  const list = document.getElementById('reminderList');
  const pending = reminders.filter(r=>r.status==='pending');
  if(!pending.length){list.innerHTML='<p style="font-size:0.8rem;color:var(--text-3)">No upcoming reminders.</p>';return;}
  list.innerHTML = pending.map(r=>`
    <div class="reminder-item ${r.type}">
      <span class="reminder-icon">${r.type==='hard'?'🚨':'🔔'}</span>
      <div class="reminder-body">
        <div class="reminder-title">${escHtml(r.title)}</div>
        <div class="reminder-time">${formatRemindTime(r.remind_at)}</div>
      </div>
      <button class="task-del-btn" onclick="removeReminder(${r.id})">
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M18 6L6 18M6 6l12 12"/></svg>
      </button>
    </div>`).join('');
}

function formatRemindTime(iso) {
  try{return new Date(iso).toLocaleString([],{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});}catch{return iso;}
}

async function saveTask() {
  const titleEl = document.getElementById('taskTitle');
  const title   = titleEl.value.trim();
  if (!title) { titleEl.focus(); return; }

  try {
    const res = await fetch('/api/tasks', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        title,
        priority:    document.getElementById('taskPriority').value,
        energy:      document.getElementById('taskEnergy').value,
        due_date:    document.getElementById('taskDue').value || null,
        est_minutes: parseInt(document.getElementById('taskMins').value) || 30,
        user_id:     state.userId,
      }),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      showToast('Failed to save: ' + (err.detail || res.status), 'red');
      return;
    }

    titleEl.value = '';
    document.getElementById('taskDue').value = '';
    document.getElementById('taskForm').classList.add('hidden');
    showToast('Task added!', 'teal');
    await loadPlanner();
  } catch (e) {
    showToast('Error: ' + e.message, 'red');
  }
}

async function toggleTask(id,status) {
  if(status==='completed') await fetch(`/api/tasks/${id}`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({status:'pending'})});
  else await fetch(`/api/tasks/${id}/complete`,{method:'POST'});
  await loadPlanner();
}

async function removeTask(id){await fetch(`/api/tasks/${id}`,{method:'DELETE'});await loadPlanner();}

async function saveReminder() {
  const title=document.getElementById('reminderTitle').value.trim();
  const remind_at=document.getElementById('reminderTime').value;
  const type=document.getElementById('reminderType').value;
  if(!title||!remind_at)return;
  await fetch('/api/reminders',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({title,remind_at,type,user_id:state.userId})});
  document.getElementById('reminderTitle').value='';
  document.getElementById('reminderTime').value='';
  document.getElementById('reminderForm').classList.add('hidden');
  await loadPlanner();
  showToast(`Reminder set for ${formatRemindTime(remind_at)} 🔔`,'teal');
}

async function removeReminder(id){await fetch(`/api/reminders/${id}`,{method:'DELETE'});await loadPlanner();}

function escHtml(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}

// ══════════════════════════════════════════════════════════════
//  INIT
// ══════════════════════════════════════════════════════════════
function init() {
  initViews();
  initChat();
  initPlanner();
  startReminderPolling();
}

init();