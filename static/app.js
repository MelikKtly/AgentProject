/* ─────────────────────────────────────────────
   AgentChat — app.js
   ─────────────────────────────────────────────*/

const API = '';          // same origin
let activeConvId = null;
let isStreaming   = false;
let originalPrompt = '';

// ── Elements ──────────────────────────────────
const convList        = document.getElementById('conversation-list');
const messagesEl      = document.getElementById('messages');
const chatTitle       = document.getElementById('chat-title');
const messageInput    = document.getElementById('message-input');
const btnSend         = document.getElementById('btn-send');
const btnNewChat      = document.getElementById('btn-new-chat');
const systemPromptEl  = document.getElementById('system-prompt-input');
const btnSavePrompt   = document.getElementById('btn-save-prompt');
const btnResetPrompt  = document.getElementById('btn-reset-prompt');
const promptStatus    = document.getElementById('prompt-status');

// ── Init ─────────────────────────────────────
(async () => {
  await loadConversations();
  await loadSystemPrompt();
})();

// ── Conversation List ─────────────────────────
async function loadConversations() {
  try {
    const res  = await fetch(`${API}/api/conversations`);
    const data = await res.json();
    renderConversations(data);
  } catch (e) {
    console.error('Konuşmalar yüklenemedi:', e);
  }
}

function renderConversations(list) {
  if (!list.length) {
    convList.innerHTML = '<li class="conv-empty-state">Henüz konuşma yok</li>';
    return;
  }
  convList.innerHTML = '';
  list.forEach(conv => {
    const li = document.createElement('li');
    li.className = 'conv-item' + (conv.id === activeConvId ? ' active' : '');
    li.dataset.id = conv.id;
    li.innerHTML = `
      <span class="conv-icon">💬</span>
      <div class="conv-info">
        <div class="conv-name" title="${escHtml(conv.title)}">${escHtml(conv.title)}</div>
        <div class="conv-meta">${conv.message_count} mesaj</div>
      </div>
      <button class="conv-delete" data-id="${conv.id}" title="Sil">✕</button>`;
    li.addEventListener('click', (e) => {
      if (e.target.closest('.conv-delete')) return;
      selectConversation(conv.id, conv.title);
    });
    li.querySelector('.conv-delete').addEventListener('click', () => deleteConversation(conv.id));
    convList.appendChild(li);
  });
}

async function selectConversation(id, title) {
  activeConvId = id;
  chatTitle.textContent = title;
  document.querySelectorAll('.conv-item').forEach(el => {
    el.classList.toggle('active', el.dataset.id === id);
  });

  try {
    const res  = await fetch(`${API}/api/conversations/${id}/messages`);
    const msgs = await res.json();
    renderMessages(msgs);
  } catch (e) {
    console.error('Mesajlar yüklenemedi:', e);
  }

  enableInput();
}

function renderMessages(msgs) {
  if (!msgs.length) {
    messagesEl.innerHTML = '<div style="text-align:center;color:var(--text-muted);padding:40px;font-size:14px;">Henüz mesaj yok. Bir şeyler yazın!</div>';
    return;
  }
  messagesEl.innerHTML = '';
  msgs.forEach(m => appendMessage(m.role, m.content));
  scrollToBottom();
}

async function deleteConversation(id) {
  if (!confirm('Bu konuşmayı silmek istediğinizden emin misiniz?')) return;
  await fetch(`${API}/api/conversations/${id}`, { method: 'DELETE' });
  if (activeConvId === id) {
    activeConvId = null;
    chatTitle.textContent = 'Bir konuşma seç veya yeni oluştur';
    messagesEl.innerHTML = buildWelcomeScreen();
    disableInput();
  }
  await loadConversations();
}

// ── New Chat ──────────────────────────────────
btnNewChat.addEventListener('click', async () => {
  const res  = await fetch(`${API}/api/conversations`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: 'Yeni Konuşma' }) });
  const conv = await res.json();
  await loadConversations();
  selectConversation(conv.id, conv.title);
});

// ── Send Message ──────────────────────────────
btnSend.addEventListener('click', sendMessage);
messageInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});
messageInput.addEventListener('input', () => {
  // auto-resize
  messageInput.style.height = 'auto';
  messageInput.style.height = Math.min(messageInput.scrollHeight, 160) + 'px';
  btnSend.disabled = !messageInput.value.trim() || isStreaming || !activeConvId;
});

async function sendMessage() {
  const text = messageInput.value.trim();
  if (!text || isStreaming || !activeConvId) return;

  isStreaming = true;
  btnSend.disabled = true;
  messageInput.value = '';
  messageInput.style.height = 'auto';

  // Render user message immediately
  appendMessage('user', text);
  scrollToBottom();

  // Typing indicator
  const typingEl = document.createElement('div');
  typingEl.className = 'message assistant';
  typingEl.id = 'typing-indicator';
  typingEl.innerHTML = `
    <div class="message-role">Agent</div>
    <div class="typing-indicator">
      <div class="typing-dot"></div>
      <div class="typing-dot"></div>
      <div class="typing-dot"></div>
    </div>`;
  messagesEl.appendChild(typingEl);
  scrollToBottom();

  // SSE streaming
  try {
    const response = await fetch(`${API}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ conversation_id: activeConvId, message: text }),
    });

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let aiText = '';
    let aiBubble = null;

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop();

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const payload = line.slice(6).trim();
        if (payload === '[DONE]') break;

        const data = JSON.parse(payload);

        if (data.chunk !== undefined) {
          // Remove typing indicator on first chunk
          const indicator = document.getElementById('typing-indicator');
          if (indicator) {
            if (!aiBubble) {
              indicator.replaceWith(buildAiMessageEl(''));
              aiBubble = messagesEl.querySelector('.message.assistant:last-child .message-bubble');
            } else {
              indicator.remove();
            }
          }
          if (!aiBubble) {
            appendMessage('assistant', '');
            aiBubble = messagesEl.querySelector('.message.assistant:last-child .message-bubble');
          }
          aiText += data.chunk;
          aiBubble.textContent = aiText;
          scrollToBottom();
        } else if (data.title) {
          // Update conversation title
          chatTitle.textContent = data.title;
          await loadConversations();
        }
      }
    }
  } catch (e) {
    const indicator = document.getElementById('typing-indicator');
    if (indicator) indicator.remove();
    appendMessage('assistant', '⚠️ Hata oluştu: ' + e.message);
    console.error(e);
  }

  isStreaming = false;
  btnSend.disabled = !messageInput.value.trim();
  scrollToBottom();
}

// ── Message Rendering ─────────────────────────
function appendMessage(role, content) {
  const el = buildAiMessageEl(content, role);
  messagesEl.appendChild(el);
}

function buildAiMessageEl(content, role = 'assistant') {
  const div = document.createElement('div');
  div.className = `message ${role}`;
  div.innerHTML = `
    <div class="message-role">${role === 'user' ? 'Siz' : 'Agent'}</div>
    <div class="message-bubble">${escHtml(content)}</div>`;
  return div;
}

function buildWelcomeScreen() {
  return `<div class="welcome-screen">
    <div class="welcome-icon">✦</div>
    <h2>AgentChat'e Hoş Geldin</h2>
    <p>Sol panelden bir konuşma seç ya da yeni bir konuşma başlat. Sağ panelden agent'ın system prompt'unu istediğin zaman düzenleyebilirsin.</p>
    <button class="btn-welcome-start" onclick="document.getElementById('btn-new-chat').click()">Yeni Konuşma Başlat</button>
  </div>`;
}

// ── System Prompt ─────────────────────────────
async function loadSystemPrompt() {
  try {
    const res  = await fetch(`${API}/api/system-prompt`);
    const data = await res.json();
    systemPromptEl.value = data.prompt;
    originalPrompt = data.prompt;
  } catch (e) {
    console.error('System prompt yüklenemedi:', e);
  }
}

btnSavePrompt.addEventListener('click', async () => {
  const prompt = systemPromptEl.value;
  try {
    await fetch(`${API}/api/system-prompt`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ prompt }),
    });
    originalPrompt = prompt;
    showPromptStatus('✓ Kaydedildi');
  } catch (e) {
    showPromptStatus('✗ Hata!');
    console.error(e);
  }
});

btnResetPrompt.addEventListener('click', async () => {
  // Delete system_prompt.txt effectively by sending empty => backend returns default
  systemPromptEl.value = '';
  await fetch(`${API}/api/system-prompt`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt: '' }),
  });
  await loadSystemPrompt();
  showPromptStatus('↩ Sıfırlandı');
});

function showPromptStatus(msg) {
  promptStatus.textContent = msg;
  promptStatus.style.opacity = '1';
  setTimeout(() => { promptStatus.style.opacity = '0'; }, 2500);
}

// ── Helpers ───────────────────────────────────
function scrollToBottom() {
  messagesEl.scrollTo({ top: messagesEl.scrollHeight, behavior: 'smooth' });
}

function enableInput() {
  messageInput.disabled = false;
  messageInput.placeholder = 'Mesajınızı yazın… (Enter: gönder, Shift+Enter: yeni satır)';
}

function disableInput() {
  messageInput.disabled = true;
  messageInput.placeholder = 'Bir konuşma seçin…';
  btnSend.disabled = true;
}

function escHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}
