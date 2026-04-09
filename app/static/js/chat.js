/* ═══════════════════════════════════════════════════════
   TPS Perfume Finder — Chat Engine
   ═══════════════════════════════════════════════════════ */

let sessionId = localStorage.getItem('tps_chat_session') || null;
let isStreaming = false;
let hasStarted = false;

const BASE = (typeof TPS_BASE !== 'undefined' ? TPS_BASE : '').replace(/\/$/, '');

const messagesEl = document.getElementById('chatMessages');
const inputEl = document.getElementById('chatInput');
const sendBtn = document.getElementById('chatSend');
const welcomeEl = document.getElementById('welcomeState');

// Enter key sends
inputEl.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
});

// Auto-focus input
inputEl.focus();

/* ── Sidebar Toggle (mobile) ──────────────────────── */
function toggleSidebar() {
    const sb = document.getElementById('sidePanel');
    if (sb) sb.classList.toggle('open');
}

/* ── Welcome → Chat transition ────────────────────── */
function startChat() {
    if (hasStarted) return;
    hasStarted = true;
    if (welcomeEl) {
        welcomeEl.style.opacity = '0';
        welcomeEl.style.transform = 'translateY(-20px)';
        welcomeEl.style.transition = 'all 0.3s ease';
        setTimeout(() => {
            welcomeEl.style.display = 'none';
            messagesEl.style.display = 'flex';
        }, 300);
    } else {
        messagesEl.style.display = 'flex';
    }
}

/* ── Quick send from sidebar/welcome prompts ──────── */
function sendQuick(btn) {
    const msg = btn.dataset.msg || btn.textContent;
    inputEl.value = msg;
    // Close mobile sidebar
    const sb = document.getElementById('sidePanel');
    if (sb) sb.classList.remove('open');
    sendMessage();
}

/* ── Add message to chat ──────────────────────────── */
function addMessage(role, content) {
    startChat();
    const div = document.createElement('div');
    div.className = `msg ${role}`;
    if (role === 'assistant') {
        div.innerHTML = renderMarkdown(content);
        enhanceLinks(div);
    } else {
        div.textContent = content;
    }
    messagesEl.appendChild(div);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return div;
}

/* ── Markdown rendering with product card detection ── */
function renderMarkdown(text) {
    if (typeof marked !== 'undefined') {
        return marked.parse(text);
    }
    return text;
}

/* ── Make product links more visual ───────────────── */
function enhanceLinks(container) {
    container.querySelectorAll('a[href*="theperfumeshop.com"]').forEach(a => {
        a.setAttribute('target', '_blank');
        a.setAttribute('rel', 'noopener');
        if (!a.querySelector('.buy-badge')) {
            const badge = document.createElement('span');
            badge.className = 'buy-badge';
            badge.innerHTML = ' <i class="bi bi-bag-heart-fill"></i> Shop';
            a.appendChild(badge);
            a.classList.add('buy-link');
        }
    });
}

/* ── Typing indicator ─────────────────────────────── */
function showTyping() {
    startChat();
    const div = document.createElement('div');
    div.className = 'typing-indicator';
    div.id = 'typingIndicator';
    div.innerHTML = '<span></span><span></span><span></span>';
    messagesEl.appendChild(div);
    messagesEl.scrollTop = messagesEl.scrollHeight;
}

function hideTyping() {
    const el = document.getElementById('typingIndicator');
    if (el) el.remove();
}

/* ── Send message ─────────────────────────────────── */
async function sendMessage() {
    const text = inputEl.value.trim();
    if (!text || isStreaming) return;

    isStreaming = true;
    sendBtn.disabled = true;
    inputEl.value = '';

    addMessage('user', text);
    showTyping();

    try {
        const resp = await fetch(BASE + '/api/agent/stream', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: text, session_id: sessionId }),
        });

        hideTyping();

        if (!resp.ok) {
            const fallback = await fetch(BASE + '/api/agent/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: text, session_id: sessionId }),
            });
            const data = await fallback.json();
            addMessage('assistant', data.reply || 'Sorry, something went wrong.');
            if (data.session_id) {
                sessionId = data.session_id;
                localStorage.setItem('tps_chat_session', sessionId);
            }
            return;
        }

        // Stream SSE
        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let msgDiv = null;
        let fullContent = '';
        let buffer = '';

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split('\n');
            buffer = lines.pop();

            for (const line of lines) {
                if (!line.startsWith('data: ')) continue;
                try {
                    const data = JSON.parse(line.slice(6));
                    if (data.done) {
                        if (data.session_id) {
                            sessionId = data.session_id;
                            localStorage.setItem('tps_chat_session', sessionId);
                        }
                        continue;
                    }
                    if (data.chunk) {
                        fullContent += data.chunk;
                        if (!msgDiv) {
                            msgDiv = addMessage('assistant', '');
                        }
                        msgDiv.innerHTML = renderMarkdown(fullContent);
                        messagesEl.scrollTop = messagesEl.scrollHeight;
                    }
                } catch (e) { /* skip */ }
            }
        }

        // Final render with enhancements
        if (msgDiv) {
            msgDiv.innerHTML = renderMarkdown(fullContent);
            enhanceLinks(msgDiv);
        } else if (fullContent) {
            const div = addMessage('assistant', fullContent);
            enhanceLinks(div);
        }
    } catch (err) {
        hideTyping();
        addMessage('assistant', 'Sorry, I had trouble connecting. Please try again.');
        console.error('Chat error:', err);
    } finally {
        isStreaming = false;
        sendBtn.disabled = false;
        inputEl.focus();
    }
}

/* ── Buy link & badge styles (injected) ───────────── */
(function injectStyles() {
    const style = document.createElement('style');
    style.textContent = `
        .buy-link {
            display: inline-flex;
            align-items: center;
            gap: 4px;
            background: rgba(224,0,52,0.1);
            padding: 4px 12px;
            border-radius: 20px;
            border-bottom: none !important;
            font-size: 0.85rem;
            transition: all 0.2s;
            margin: 2px 0;
        }
        .buy-link:hover {
            background: rgba(224,0,52,0.25);
            color: white !important;
        }
        .buy-badge {
            font-size: 0.75rem;
            opacity: 0.8;
        }
        .buy-badge i { font-size: 0.7rem; }
    `;
    document.head.appendChild(style);
})();
