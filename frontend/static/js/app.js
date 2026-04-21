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
  sessionId:     null, // Set dynamically
  activeSessionId: null,
  sessions:      [],
  sidebarVisible: localStorage.getItem('utopia_sidebar_visible') !== 'false',
  isTyping:      false,
  taskFilter:    'all',
  focusActive:   false,
  focusSessionId: null,
  focusStart:    null,
  focusInterval: null,
  activeReminderId: null,
  voiceEnabled:    localStorage.getItem('utopia_voice_enabled') === 'true',
  voiceGender:     localStorage.getItem('utopia_voice_gender') || 'female',
  isListening:     false,
  ws:              null,
  callModeActive:  false,
};

function initWebSocket() {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const wsUrl = `${protocol}//${window.location.host}/ws/${state.userId}`;
  state.ws = new WebSocket(wsUrl);
  
  state.ws.onmessage = (e) => {
    try {
      const data = JSON.parse(e.data);
      if (data.type === 'proactive') {
        showToast(data.content, 'teal');
        if (state.voiceEnabled) speak(data.content);
      }
    } catch {}
  };
  
  state.ws.onclose = () => {
    setTimeout(initWebSocket, 5000); // Reconnect
  };
}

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
  let knowledgeInited = false;
  document.querySelectorAll('.nav-pill').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.nav-pill').forEach(b=>b.classList.remove('active'));
      btn.classList.add('active');
      document.querySelectorAll('.view').forEach(v=>v.classList.remove('active'));
      document.getElementById(`view-${btn.dataset.view}`).classList.add('active');
      if (btn.dataset.view === 'planner') loadPlanner();
      if (btn.dataset.view === 'learn') {
        if (!knowledgeInited) {
          initKnowledge();
          knowledgeInited = true;
        }
        loadDocuments();
      }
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
  document.querySelectorAll('.prompt-card').forEach(btn => {
    btn.addEventListener('click', () => {
      inputEl.value=btn.dataset.prompt; inputEl.dispatchEvent(new Event('input')); handleSend();
    });
  });
  
  document.getElementById('sidebarToggle').addEventListener('click', toggleSidebar);
  document.getElementById('newChatBtn').addEventListener('click', createNewSession);

  applySidebarState();
  loadSessions();
  requestNotificationPermission();
}

// ── Sidebar & Sessions ──────────────────────────────────────
function toggleSidebar() {
  state.sidebarVisible = !state.sidebarVisible;
  localStorage.setItem('utopia_sidebar_visible', state.sidebarVisible);
  applySidebarState();
}

function applySidebarState() {
  const app = document.getElementById('app');
  if (state.sidebarVisible) app.classList.remove('sidebar-collapsed');
  else app.classList.add('sidebar-collapsed');
}

async function loadSessions() {
  try {
    const res = await fetch(`/api/sessions/${state.userId}`);
    state.sessions = await res.json();
    
    if (state.sessions.length === 0) {
      await createNewSession();
    } else {
      const lastSession = state.sessions[0];
      switchSession(lastSession.session_id);
    }
    renderSessions();
  } catch (e) { console.error('Load sessions fail', e); }
}

async function createNewSession() {
  try {
    const res = await fetch('/api/sessions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: state.userId })
    });
    const newSession = await res.json();
    state.sessions.unshift(newSession);
    switchSession(newSession.session_id);
    renderSessions();
    if (!state.sidebarVisible && window.innerWidth < 768) toggleSidebar();
  } catch (e) { console.error('Create session fail', e); }
}

function switchSession(sessionId) {
  state.activeSessionId = sessionId;
  state.sessionId = sessionId;
  messagesEl.innerHTML = '';
  splash.classList.remove('hidden');
  updateHeadline();
  loadHistory(sessionId);
  renderSessions();
}

async function deleteSession(e, sessionId) {
  e.stopPropagation();
  if (!confirm('Delete this session?')) return;
  try {
    await fetch(`/api/sessions/${sessionId}`, { method: 'DELETE' });
    state.sessions = state.sessions.filter(s => s.session_id !== sessionId);
    if (state.activeSessionId === sessionId) {
      if (state.sessions.length > 0) switchSession(state.sessions[0].session_id);
      else createNewSession();
    }
    renderSessions();
  } catch (e) { console.error('Delete session fail', e); }
}

function renderSessions() {
  const list = document.getElementById('sessionList');
  list.innerHTML = state.sessions.map(s => `
    <div class="session-item ${s.session_id === state.activeSessionId ? 'active' : ''}" onclick="switchSession('${s.session_id}')">
      <span class="session-title">${s.title}</span>
      <button class="session-delete" onclick="deleteSession(event, '${s.session_id}')">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6L6 18M6 6l12 12"/></svg>
      </button>
    </div>
  `).join('');
}

// ── Daily Headlines ──────────────────────────────────────────
const HEADLINES = [
  "What are we building together today?",
  "Another day, another idea. Let's go.",
  "Tell me something only I would understand.",
  "Your AI companion missed you today.",
  "Ready when you are.",
  "The world is quiet. Let's make some noise.",
  "Structure is the key to freedom. Let's plan.",
  "What's the one thing that will make today a win?",
  "A masterpiece is built one brick at a time.",
  "Your potential is endless. Where do we start?"
];

// ══════════════════════════════════════════════════════════════════════
// Theme toggle & persistence (Dark default, optional light theme)
// Key: localStorage 'utopia-theme' (values: 'dark' | 'light')
// Applies `.theme-light` on <html> when light theme is active.
// ═════════════════════════════════════════════════════════════════════=
function applyThemeClass(theme) {
  const html = document.documentElement;
  if (theme === 'light') html.classList.add('theme-light');
  else html.classList.remove('theme-light');
}

function setTheme(theme) {
  try {
    localStorage.setItem('utopia-theme', theme);
  } catch (e) {}
  applyThemeClass(theme);
  updateThemeToggleUI(theme);
}

function toggleTheme() {
  const current = (localStorage.getItem('utopia-theme') === 'light') ? 'light' : 'dark';
  const next = current === 'light' ? 'dark' : 'light';
  setTheme(next);
}

function updateThemeToggleUI(theme) {
  const btn = document.getElementById('themeToggle');
  if (!btn) return;
  if (theme === 'light') {
    btn.textContent = '☀︎';
    btn.setAttribute('aria-pressed', 'true');
    btn.title = 'Light theme';
  } else {
    btn.textContent = '🌙';
    btn.setAttribute('aria-pressed', 'false');
    btn.title = 'Dark theme';
  }
}

function initThemeToggle() {
  // Apply saved theme (double-check) and wire up button
  const saved = (localStorage.getItem('utopia-theme') === 'light') ? 'light' : 'dark';
  applyThemeClass(saved);
  updateThemeToggleUI(saved);

  const btn = document.getElementById('themeToggle');
  if (!btn) return;
  btn.addEventListener('click', (e) => { e.preventDefault(); toggleTheme(); });
}

// Initialize theme UI after DOM is ready (script is loaded at end of body)
try { initThemeToggle(); } catch (e) {}

function updateHeadline() {
  const headlineEl = document.querySelector('.splash-title');
  if (!headlineEl) return;
  
  // Hash function for date-based index
  const dateStr = new Date().toDateString();
  let hash = 0;
  for (let i = 0; i < dateStr.length; i++) {
    hash = ((hash << 5) - hash) + dateStr.charCodeAt(i);
    hash |= 0;
  }
  const index = Math.abs(hash) % HEADLINES.length;
  headlineEl.innerHTML = `${HEADLINES[index]}<br/><em>for you.</em>`;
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
    const res = await sendMessage(text);
    typingEl.remove();
    appendMessage('utopia', res.reply, res.file_url);
    if (state.voiceEnabled) speak(res.reply);
    
    // Refresh sessions to show auto-generated title if needed
    loadSessions();
    
    // Parse AI schedule response
    tryParseSchedule(res.reply);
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
  return await res.json();
}

// ── Voice Implementation ──────────────────────────────────────
let recognition = null;
if ('webkitSpeechRecognition' in window) {
  recognition = new webkitSpeechRecognition();
  recognition.continuous = false;
  recognition.interimResults = false;
  recognition.onresult = (e) => {
    const t = e.results[0][0].transcript;
    inputEl.value = t;
    if (state.callModeActive) {
      updateCallStatus('Processing...');
    } else {
      inputEl.dispatchEvent(new Event('input'));
    }
    handleSend();
  };
  recognition.onend = () => { 
    state.isListening = false; 
    updateVoiceUI(); 
  };
  recognition.onerror = (err) => {
    console.error('[SpeechRecognition Error]', err);
    state.isListening = false;
    updateVoiceUI();
    if (state.callModeActive && err.error !== 'no-speech') {
      showToast('Microphone error: ' + err.error, 'red');
      endVoiceCall();
    }
  };
}

function toggleListen() {
  if (!recognition) { showToast('Speech recognition not supported', 'red'); return; }
  if (state.isListening) { recognition.stop(); }
  else { recognition.start(); state.isListening = true; }
  updateVoiceUI();
}

function speak(text, callback = null) {
  if (!window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  
  // Strip emojis and non-speech symbols
  const cleanText = text.replace(/[\u{1F300}-\u{1F9FF}\u{2600}-\u{26FF}\u{2700}-\u{27BF}\u{1F000}-\u{1F02F}\u{1F0A0}-\u{1F0FF}\u{1F100}-\u{1F64F}\u{1F680}-\u{1F6FF}\u{1F910}-\u{1F96B}\u{1F980}-\u{1F9E0}]/gu, '')
                        .replace(/\{.*?\}/g, '')
                        .trim();
  
  if (!cleanText) { if(callback) callback(); return; }

  const utter = new SpeechSynthesisUtterance(cleanText);
  const voices = window.speechSynthesis.getVoices();
  const target = voices.find(v => 
    state.voiceGender === 'female' ? v.name.includes('Female') || v.name.includes('Zira') || v.name.includes('Google UK English Female')
    : v.name.includes('Male') || v.name.includes('David') || v.name.includes('Google UK English Male')
  ) || voices[0];
  if (target) utter.voice = target;
  utter.pitch = 1.1; utter.rate = 1.0;

  if (state.callModeActive) {
    updateCallStatus('Speaking...');
    document.getElementById('callAura').className = 'call-aura speaking';
  }

  utter.onend = () => {
    if (state.callModeActive) {
      document.getElementById('callAura').className = 'call-aura';
      if (callback) callback();
      else if (state.callModeActive) {
        // Auto restart listening for call mode after AI finishes speaking
        setTimeout(toggleListen, 600); 
      }
    }
    if (!state.callModeActive) updateVoiceUI();
  };
  window.speechSynthesis.speak(utter);
}

function updateVoiceUI() {
  const btn = document.getElementById('voiceToggleBtn');
  if (btn) btn.classList.toggle('listening', state.isListening);
  
  if (state.callModeActive) {
    const aura = document.getElementById('callAura');
    if (aura) aura.className = `call-aura ${state.isListening ? 'listening' : ''}`;
    
    let statusText = 'Connected';
    if (state.isListening) statusText = 'Listening to you...';
    else if (state.isTyping) statusText = 'Utopia is getting you...';
    else if (window.speechSynthesis.speaking) statusText = 'Utopia is speaking...';
    
    updateCallStatus(statusText);
  }
}

function updateCallStatus(text) {
  const el = document.getElementById('callStatus');
  if (el) el.textContent = text;
}

function playRingSound() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const playTone = (freq, start, vol=0.05) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(freq, ctx.currentTime);
      gain.gain.setValueAtTime(0, ctx.currentTime);
      gain.gain.linearRampToValueAtTime(vol, ctx.currentTime + start + 0.1);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + start + 1.2);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(ctx.currentTime + start);
      osc.stop(ctx.currentTime + start + 1.5);
    };
    playTone(440, 0);
    playTone(554.37, 0.1);
  } catch(e) { console.error('Audio fail', e); }
}

// ── Call Mode Handlers ─────────────────────────────────────
function startVoiceCall() {
  inputEl.value = ''; 
  state.callModeActive = true;
  state.voiceEnabled = true;
  // Ensure Utopia uses female voice in call mode (persist preference)
  state.voiceGender = 'female';
  try { localStorage.setItem('utopia_voice_gender', 'female'); } catch (e) {}

  if (state.isListening && recognition) {
    recognition.stop();
    state.isListening = false;
  }

  document.getElementById('callOverlay').classList.remove('hidden');
  updateCallStatus('Connecting...');
  
  playRingSound();

  setTimeout(() => {
    if (state.callModeActive && !state.isListening) {
      toggleListen();
    }
  }, 1200);
}

function endVoiceCall() {
  state.callModeActive = false;
  document.getElementById('callOverlay').classList.add('hidden');
  if (recognition) recognition.stop();
  if (window.speechSynthesis) window.speechSynthesis.cancel();
  showToast('Call ended', 'amber');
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

function appendMessage(role, content, fileUrl = null) {
  const wrap=document.createElement('div'); wrap.className=`message ${role}`;
  const avatar=document.createElement('div'); avatar.className='msg-avatar';
  // Use Nobara avatar image for Utopia messages, keep user icon as SVG
  avatar.innerHTML = role === 'user'
    ? `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`
    : `<img src="/static/img/nobara_avatar.png" alt="Utopia">`;
  const body=document.createElement('div'); body.className='msg-body';
  const bubble=document.createElement('div'); bubble.className='msg-bubble'; 
  bubble.innerHTML=formatMessage(content);
  
  if (fileUrl) {
    const card = document.createElement('div');
    card.className = 'download-card';
    const ext = fileUrl.split('.').pop();
    card.innerHTML = `
      <div class="dl-icon">${ext.toUpperCase()}</div>
      <div class="dl-info">
        <div class="dl-name">${fileUrl.split('/').pop()}</div>
        <a href="${fileUrl}" download class="dl-link">Download File</a>
      </div>
    `;
    bubble.appendChild(card);
  }

  const meta=document.createElement('div'); meta.className='msg-meta'; meta.textContent=formatTime(new Date());
  body.appendChild(bubble); body.appendChild(meta); wrap.appendChild(avatar); wrap.appendChild(body);
  messagesEl.appendChild(wrap); scrollToBottom(); return wrap;
}

function appendTyping() {
  const w=document.createElement('div'); w.className='message utopia typing-indicator';
  // show image for typing avatar as well
  w.innerHTML=`<div class="msg-avatar"><img src="/static/img/nobara_avatar.png" alt="Utopia"></div><div class="msg-body"><div class="msg-bubble"><div class="typing-dots"><span></span><span></span><span></span></div></div></div>`;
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

async function loadHistory(sessionId) {
  const sid = sessionId || state.sessionId;
  if (!sid) return;
  try {
    const res=await fetch(`/api/history/${sid}`); if(!res.ok) return;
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

function escHtml(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#039;');}

// ══════════════════════════════════════════════════════════════
//  INIT
// ══════════════════════════════════════════════════════════════
function init() {
  initViews();
  initChat();
  initPlanner();
  initCompanionUI();
  initWebSocket();
  startReminderPolling();
}

function initCompanionUI() {
  const vToggle = document.getElementById('voiceToggleBtn');
  if (vToggle) vToggle.addEventListener('click', toggleListen);

  const gSelect = document.getElementById('voiceGenderSelect');
  if (gSelect) {
    gSelect.value = state.voiceGender;
    gSelect.addEventListener('change', (e) => {
      state.voiceGender = e.target.value;
      localStorage.setItem('utopia_voice_gender', state.voiceGender);
      showToast(`Voice set to ${state.voiceGender} mode`, 'teal');
    });
  }

  // Voice toggle double click for persistent mode
  vToggle?.addEventListener('dblclick', () => {
    state.voiceEnabled = !state.voiceEnabled;
    localStorage.setItem('utopia_voice_enabled', state.voiceEnabled);
    showToast(`Voice feedback ${state.voiceEnabled ? 'ON' : 'OFF'}`, 'amber');
  });
  // Keep companion UI init lightweight; other initializers are called on DOMContentLoaded
  updateHeadline();
}

// ══════════════════════════════════════════════════════════════
//  STAGE 4 — INTELLIGENCE HUB
// ══════════════════════════════════════════════════════════════

const kb = {
  mode:       'chat',     // chat | search | docs
  docsActive: true,
  webActive:  true,
  sending:    false,
  inited:     false,
};

// ── Init ──────────────────────────────────────────────────────
function initKnowledge() {
  if (kb.inited) return;
  kb.inited = true;

  // Mode buttons
  document.querySelectorAll('.kb-mode-btn').forEach(btn => {
    btn.addEventListener('click', () => switchKbPanel(btn.dataset.mode));
  });

  // Upload triggers
  const fileInput = document.getElementById('fileInput');
  document.getElementById('kbUploadBtn').addEventListener('click',  () => fileInput.click());
  document.getElementById('kbUploadBtn2').addEventListener('click', () => fileInput.click());
  fileInput.addEventListener('change', e => {
    if (e.target.files[0]) { uploadFile(e.target.files[0]); e.target.value = ''; }
  });

  // Drop zone
  const zone = document.getElementById('uploadZone');
  zone.addEventListener('click',    () => fileInput.click());
  zone.addEventListener('dragover',  e => { e.preventDefault(); zone.classList.add('drag-over'); });
  zone.addEventListener('dragleave', e => { if (!zone.contains(e.relatedTarget)) zone.classList.remove('drag-over'); });
  zone.addEventListener('drop', e => {
    e.preventDefault(); zone.classList.remove('drag-over');
    if (e.dataTransfer.files[0]) uploadFile(e.dataTransfer.files[0]);
  });

  // KB chat input
  const kbInput = document.getElementById('kbInput');
  kbInput.addEventListener('input', autoResizeKb);
  kbInput.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendKbMessage(); }
  });
  document.getElementById('kbSendBtn').addEventListener('click', sendKbMessage);

  // Tag toggles
  document.getElementById('kbTagDocs').addEventListener('click', () => {
    kb.docsActive = !kb.docsActive;
    document.getElementById('kbTagDocs').classList.toggle('active', kb.docsActive);
  });
  document.getElementById('kbTagWeb').addEventListener('click', () => {
    kb.webActive = !kb.webActive;
    document.getElementById('kbTagWeb').classList.toggle('active', kb.webActive);
  });

  // Suggestion chips
  document.querySelectorAll('.kb-suggestion').forEach(btn => {
    btn.addEventListener('click', () => {
      document.getElementById('kbInput').value = btn.dataset.q;
      sendKbMessage();
    });
  });

  // Web search panel
  document.getElementById('webSearchBtn').addEventListener('click', doWebSearch);
  document.getElementById('webSearchInput').addEventListener('keydown', e => {
    if (e.key === 'Enter') doWebSearch();
  });

  // Doc ask
  document.getElementById('docAskBtn').addEventListener('click', doDocAsk);
  document.getElementById('docAskInput').addEventListener('keydown', e => {
    if (e.key === 'Enter') doDocAsk();
  });
}

function autoResizeKb() {
  const ta = document.getElementById('kbInput');
  ta.style.height = 'auto';
  ta.style.height = Math.min(ta.scrollHeight, 140) + 'px';
}

function switchKbPanel(mode) {
  kb.mode = mode;
  document.querySelectorAll('.kb-mode-btn').forEach(b => b.classList.toggle('active', b.dataset.mode === mode));
  document.querySelectorAll('.kb-panel').forEach(p => p.classList.remove('active'));
  document.getElementById(`panel-${mode}`).classList.add('active');
  if (mode === 'docs') loadDocuments();
}

// ── KB Chat ───────────────────────────────────────────────────
async function sendKbMessage() {
  const input = document.getElementById('kbInput');
  const text  = input.value.trim();
  if (!text || kb.sending) return;

  // Hide welcome screen
  const welcome = document.querySelector('.kb-welcome');
  if (welcome) welcome.style.display = 'none';

  appendKbMessage('user', text);
  input.value = ''; input.style.height = 'auto';
  kb.sending = true;
  document.getElementById('kbSendBtn').disabled = true;

  const typingEl = appendKbTyping();

  try {
    // Build message with context prefixes
    let msg = text;
    if (kb.webActive && !text.toLowerCase().startsWith('search')) {
      msg = `Search and answer: ${text}`;
    }

    const res = await fetch('/api/chat', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({
        message:    msg,
        session_id: `kb_${state.userId}`,
        user_id:    state.userId,
      }),
    });

    typingEl.remove();
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    appendKbMessage('utopia', data.reply, { web: kb.webActive, docs: kb.docsActive });
  } catch (e) {
    typingEl.remove();
    appendKbMessage('utopia', `Something went wrong: ${e.message}`);
  } finally {
    kb.sending = false;
    document.getElementById('kbSendBtn').disabled = false;
  }
}

function appendKbMessage(role, text, sources = {}) {
  const msgs = document.getElementById('kbMessages');
  const wrap = document.createElement('div');
  wrap.className = `kb-msg ${role}`;

  const avatar = document.createElement('div');
  avatar.className = 'kb-msg-avatar';
  avatar.innerHTML = role === 'user'
    ? `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`
    : 'U';

  const bubble = document.createElement('div');
  bubble.className = 'kb-msg-bubble';
  bubble.innerHTML = formatMessage(text);

  // Source tags
  if (role === 'utopia' && (sources.web || sources.docs)) {
    const srcRow = document.createElement('div');
    srcRow.className = 'kb-msg-source';
    if (sources.web)  srcRow.innerHTML += `<span class="kb-msg-source-tag web">⊕ Web</span>`;
    if (sources.docs) srcRow.innerHTML += `<span class="kb-msg-source-tag doc">◈ Docs</span>`;
    bubble.appendChild(srcRow);
  }

  wrap.appendChild(avatar);
  wrap.appendChild(bubble);
  msgs.appendChild(wrap);
  msgs.scrollTop = msgs.scrollHeight;
  return wrap;
}

function appendKbTyping() {
  const msgs = document.getElementById('kbMessages');
  const wrap = document.createElement('div');
  wrap.className = 'kb-msg utopia kb-typing';
  wrap.innerHTML = `<div class="kb-msg-avatar">U</div><div class="kb-msg-bubble"><div class="typing-dots"><span></span><span></span><span></span></div></div>`;
  msgs.appendChild(wrap);
  msgs.scrollTop = msgs.scrollHeight;
  return wrap;
}

// ── Web Search Panel ──────────────────────────────────────────
async function doWebSearch() {
  const input   = document.getElementById('webSearchInput');
  const query   = input.value.trim();
  const results = document.getElementById('webSearchResults');
  if (!query) return;

  results.innerHTML = `<div class="kb-search-loading"><div class="typing-dots"><span></span><span></span><span></span></div><span>Searching the web…</span></div>`;

  try {
    const res  = await fetch('/api/chat', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({
        message:    `Search: ${query}`,
        session_id: `websearch_${state.userId}`,
        user_id:    state.userId,
      }),
    });
    const data = await res.json();
    results.innerHTML = `
      <div class="kb-search-card">
        <div class="kb-search-card-label">⊕ Web result for: ${escHtml(query)}</div>
        <div class="kb-search-card-text">${formatMessage(data.reply)}</div>
      </div>`;
  } catch (e) {
    results.innerHTML = `<div class="kb-search-card" style="border-color:var(--red)"><div class="kb-search-card-text" style="color:var(--red)">Search failed: ${escHtml(e.message)}</div></div>`;
  }
}

// ── Docs Panel ────────────────────────────────────────────────
async function uploadFile(file) {
  const MAX_MB = 20;
  if (file.size > MAX_MB * 1024 * 1024) { showToast(`Max file size is ${MAX_MB}MB`, 'red'); return; }

  const progress = document.getElementById('uploadProgress');
  const barFill  = document.getElementById('uploadBarFill');
  const statusEl = document.getElementById('uploadStatus');
  progress.classList.remove('hidden');
  barFill.style.width  = '20%';
  statusEl.textContent = 'Reading…';

  const form = new FormData();
  form.append('file',    file);
  form.append('user_id', state.userId);

  try {
    barFill.style.width  = '55%';
    statusEl.textContent = 'Indexing…';
    const res  = await fetch('/api/documents/upload', { method: 'POST', body: form });
    const data = await res.json();
    barFill.style.width = '100%';

    if (!res.ok) {
      showToast('Upload failed: ' + (data.detail || res.status), 'red');
      statusEl.textContent = 'Failed';
    } else {
      statusEl.textContent = `Done — ${data.chunks} chunks`;
      showToast(`"${file.name}" indexed ✦`, 'teal');
      await loadDocuments();
      // Switch to docs panel to show it
      switchKbPanel('docs');
    }
  } catch (e) {
    statusEl.textContent = 'Error';
    showToast('Error: ' + e.message, 'red');
  } finally {
    setTimeout(() => { progress.classList.add('hidden'); barFill.style.width = '0%'; }, 3000);
  }
}

async function loadDocuments() {
  try {
    const res  = await fetch(`/api/documents/${state.userId}`);
    const data = await res.json();
    renderDocuments(data.documents || []);
  } catch {}
}

function renderDocuments(docs) {
  const grid    = document.getElementById('docList');
  const askBox  = document.getElementById('kbDocAsk');
  const countEl = document.getElementById('kbDocCount');
  const subtitle = document.getElementById('kbDocsSubtitle');

  // Update badge
  if (docs.length > 0) {
    countEl.textContent = docs.length;
    countEl.classList.remove('hidden');
    askBox.classList.remove('hidden');
    subtitle.textContent = `${docs.length} document${docs.length > 1 ? 's' : ''} indexed in your knowledge base`;
  } else {
    countEl.classList.add('hidden');
    askBox.classList.add('hidden');
    subtitle.textContent = 'Upload documents, Utopia reads and remembers them';
  }

  if (!docs.length) {
    grid.innerHTML = '<div class="kb-empty-docs">No documents yet — upload one above</div>';
    return;
  }

  const icons = { pdf: '📄', txt: '📝', md: '📋', docx: '📘' };
  grid.innerHTML = docs.map(d => {
    const ext  = (d.filename || '').split('.').pop().toLowerCase();
    const icon = icons[ext] || '📄';
    const date = d.uploaded ? new Date(d.uploaded).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : '';
    return `
      <div class="kb-doc-card" onclick="askAboutDoc('${escHtml(d.filename)}')">
        <button class="kb-doc-card-del" onclick="event.stopPropagation();deleteDocument('${d.doc_id}')" title="Remove">✕</button>
        <div class="kb-doc-card-icon">${icon}</div>
        <div class="kb-doc-card-name">${escHtml(d.filename)}</div>
        <div class="kb-doc-card-meta">${d.chunks} chunks · ${date}</div>
      </div>`;
  }).join('');
}

function askAboutDoc(filename) {
  document.getElementById('docAskInput').value = `What is this document about? (${filename})`;
  document.getElementById('docAskInput').focus();
}

async function doDocAsk() {
  const input  = document.getElementById('docAskInput');
  const result = document.getElementById('docAskResult');
  const query  = input.value.trim();
  if (!query) return;

  result.textContent = '…';
  result.classList.add('visible');

  try {
    const searchRes  = await fetch('/api/documents/search', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, user_id: state.userId }),
    });
    const searchData = await searchRes.json();
    const hits = searchData.results || [];

    if (!hits.length) {
      result.innerHTML = '<em style="color:var(--text-3)">No relevant content found in your documents.</em>';
      return;
    }

    const ctx    = hits.map(h => `[From: ${h.filename}]\n${h.content}`).join('\n\n');
    const prompt = `Based on the user's uploaded documents, answer: "${query}"\n\nRelevant excerpts:\n${ctx}\n\nAnswer directly and cite the source document.`;
    const chatRes  = await fetch('/api/chat', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: prompt, session_id: `docs_${state.userId}`, user_id: state.userId }),
    });
    const chatData = await chatRes.json();
    result.innerHTML = formatMessage(chatData.reply || 'No answer.');
  } catch (e) {
    result.innerHTML = `<em style="color:var(--red)">Error: ${escHtml(e.message)}</em>`;
  }
}

async function deleteDocument(docId) {
  try {
    await fetch(`/api/documents/${state.userId}/${docId}`, { method: 'DELETE' });
    showToast('Document removed', 'teal');
    await loadDocuments();
  } catch (e) {
    showToast('Failed: ' + e.message, 'red');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  initWebSocket();
  initViews();
  initPlanner();
  initChat();
  startReminderPolling();
  updateHeadline();
  
  // Call Mode Buttons
  document.getElementById('startCallBtn')?.addEventListener('click', startVoiceCall);
  document.getElementById('endCallBtn')?.addEventListener('click', endVoiceCall);
});