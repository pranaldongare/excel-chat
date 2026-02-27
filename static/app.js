/**
 * Excel Chat — Frontend Application
 * Handles file upload, chat messaging, and reasoning trace display.
 */

// ─── State ───
let dataLoaded = false;

// ─── DOM Elements ───
const uploadSection = document.getElementById('uploadSection');
const chatSection = document.getElementById('chatSection');
const dataInfo = document.getElementById('dataInfo');
const dataFileName = document.getElementById('dataFileName');
const tableDetails = document.getElementById('tableDetails');
const toggleTablesBtn = document.getElementById('toggleTables');
const tableToggleText = document.getElementById('tableToggleText');
const chatMessages = document.getElementById('chatMessages');
const questionInput = document.getElementById('questionInput');
const sendBtn = document.getElementById('sendBtn');
const clearBtn = document.getElementById('clearBtn');
const dropZone = document.getElementById('dropZone');
const fileInput = document.getElementById('fileInput');
const uploadProgress = document.getElementById('uploadProgress');

// ─── File Upload ───

dropZone.addEventListener('click', () => fileInput.click());

dropZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropZone.classList.add('drag-over');
});

dropZone.addEventListener('dragleave', () => {
    dropZone.classList.remove('drag-over');
});

dropZone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropZone.classList.remove('drag-over');
    const files = e.dataTransfer.files;
    if (files.length > 0) uploadFile(files[0]);
});

fileInput.addEventListener('change', () => {
    if (fileInput.files.length > 0) uploadFile(fileInput.files[0]);
});

async function uploadFile(file) {
    const allowed = ['.xlsx', '.xls', '.csv'];
    const ext = '.' + file.name.split('.').pop().toLowerCase();
    if (!allowed.includes(ext)) {
        alert('Please upload an Excel (.xlsx, .xls) or CSV file.');
        return;
    }

    // Show progress
    uploadProgress.style.display = 'block';
    const progressFill = uploadProgress.querySelector('.progress-fill');
    const progressText = uploadProgress.querySelector('.progress-text');
    progressFill.style.width = '30%';
    progressText.textContent = 'Uploading...';

    const formData = new FormData();
    formData.append('file', file);

    try {
        progressFill.style.width = '60%';
        progressText.textContent = 'Processing data...';

        const response = await fetch('/api/upload', {
            method: 'POST',
            body: formData,
        });

        const data = await response.json();

        if (data.success) {
            progressFill.style.width = '100%';
            progressText.textContent = 'Done!';

            setTimeout(() => {
                showChatInterface(data);
            }, 500);
        } else {
            progressFill.style.width = '0%';
            progressText.textContent = `Error: ${data.error}`;
            setTimeout(() => {
                uploadProgress.style.display = 'none';
            }, 3000);
        }
    } catch (error) {
        progressFill.style.width = '0%';
        progressText.textContent = `Upload failed: ${error.message}`;
        setTimeout(() => {
            uploadProgress.style.display = 'none';
        }, 3000);
    }
}

function showChatInterface(uploadData) {
    dataLoaded = true;

    // Hide upload, show chat
    uploadSection.style.display = 'none';
    chatSection.style.display = 'flex';
    dataInfo.style.display = 'block';
    clearBtn.style.display = 'flex';

    // Set file name
    dataFileName.textContent = uploadData.file_name || 'Data loaded';

    // Populate table details
    renderTableDetails(uploadData.tables || []);
}

function renderTableDetails(tables) {
    tableDetails.innerHTML = tables.map(t => `
        <div class="table-card">
            <div class="table-card-header">
                <span class="table-name">${t.table_name}</span>
                <span class="table-rows">${t.row_count} rows</span>
            </div>
            <div class="table-columns">
                ${t.columns.map(c => `<span class="column-chip">${c.name}</span>`).join('')}
            </div>
        </div>
    `).join('');
}

// ─── Table Toggle ───

let tablesVisible = false;
toggleTablesBtn.addEventListener('click', () => {
    tablesVisible = !tablesVisible;
    tableDetails.style.display = tablesVisible ? 'block' : 'none';
    tableToggleText.textContent = tablesVisible ? 'Hide Tables' : 'Show Tables';
    toggleTablesBtn.querySelector('svg').style.transform = tablesVisible ? 'rotate(180deg)' : '';
});

// ─── Chat Input ───

questionInput.addEventListener('input', () => {
    sendBtn.disabled = !questionInput.value.trim();
    // Auto-resize textarea
    questionInput.style.height = 'auto';
    questionInput.style.height = Math.min(questionInput.scrollHeight, 120) + 'px';
});

questionInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        if (questionInput.value.trim()) sendMessage();
    }
});

sendBtn.addEventListener('click', () => {
    if (questionInput.value.trim()) sendMessage();
});

// ─── Tip Clicks ───
document.querySelectorAll('.tip').forEach(tip => {
    tip.addEventListener('click', () => {
        questionInput.value = tip.textContent.replace(/^"|"$/g, '');
        questionInput.dispatchEvent(new Event('input'));
        questionInput.focus();
    });
});

// ─── Clear Data ───
clearBtn.addEventListener('click', async () => {
    if (!confirm('Clear all loaded data? This will remove all uploaded files and chat history.')) return;

    try {
        await fetch('/api/clear', { method: 'POST' });
    } catch (e) { /* ignore */ }

    dataLoaded = false;
    uploadSection.style.display = 'flex';
    chatSection.style.display = 'none';
    dataInfo.style.display = 'none';
    clearBtn.style.display = 'none';
    uploadProgress.style.display = 'none';
    chatMessages.innerHTML = renderWelcomeMessage();
    fileInput.value = '';
});

// ─── Send Message ───

async function sendMessage() {
    const question = questionInput.value.trim();
    if (!question) return;

    // Clear welcome message if present
    const welcome = chatMessages.querySelector('.welcome-message');
    if (welcome) welcome.remove();

    // Add user message
    addMessage('user', question);

    // Clear input
    questionInput.value = '';
    questionInput.style.height = 'auto';
    sendBtn.disabled = true;
    questionInput.disabled = true;

    // Show typing indicator
    showTypingIndicator();

    try {
        const response = await fetch('/api/query', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ question }),
        });

        const data = await response.json();
        removeTypingIndicator();

        if (data.success !== false && data.answer) {
            addAgentMessage(data.answer, data.reasoning_trace || [], data.steps_taken || 1);
        } else {
            addMessage('agent', `<div class="error-message">${data.error || 'An unexpected error occurred.'}</div>`);
        }
    } catch (error) {
        removeTypingIndicator();
        addMessage('agent', `<div class="error-message">Connection error: ${error.message}</div>`);
    }

    questionInput.disabled = false;
    questionInput.focus();
}

// ─── Message Rendering ───

function addMessage(type, content) {
    const div = document.createElement('div');
    div.className = `message message-${type}`;
    div.innerHTML = `<div class="message-bubble">${type === 'user' ? escapeHtml(content) : content}</div>`;
    chatMessages.appendChild(div);
    scrollToBottom();
}

function addAgentMessage(answer, trace, steps) {
    const div = document.createElement('div');
    div.className = 'message message-agent';

    const renderedAnswer = renderMarkdown(answer);
    const traceId = 'trace-' + Date.now();

    let traceHtml = '';
    if (trace && trace.length > 0) {
        traceHtml = `
            <button class="reasoning-toggle" onclick="toggleTrace('${traceId}', this)">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <polyline points="6 9 12 15 18 9"/>
                </svg>
                Agent Reasoning (${trace.length} step${trace.length > 1 ? 's' : ''})
            </button>
            <div id="${traceId}" class="reasoning-trace" style="display:none;">
                ${trace.map(step => renderTraceStep(step)).join('')}
            </div>
        `;
    }

    const stepsHtml = steps > 1 ? `<div class="steps-badge">⚡ ${steps} reasoning steps</div>` : '';

    div.innerHTML = `
        <div class="message-bubble">${renderedAnswer}</div>
        ${stepsHtml}
        ${traceHtml}
    `;

    chatMessages.appendChild(div);
    scrollToBottom();
}

function renderTraceStep(step) {
    const isSQL = step.action === 'sql_query';
    const actionClass = isSQL ? 'trace-action-sql' : 'trace-action-answer';
    const actionLabel = isSQL ? 'SQL Query' : 'Answer';

    let content = '';
    if (step.thought) {
        content += `<div class="trace-thought">${escapeHtml(step.thought)}</div>`;
    }
    if (step.action_input) {
        content += `<div class="trace-sql">${escapeHtml(step.action_input)}</div>`;
    }
    if (step.observation) {
        content += `<div class="trace-observation">${escapeHtml(step.observation)}</div>`;
    }

    return `
        <div class="trace-step">
            <div class="trace-step-header">
                <span class="trace-step-number">${step.step}</span>
                <span class="trace-step-action ${actionClass}">${actionLabel}</span>
            </div>
            ${content}
        </div>
    `;
}

// Global function for onclick
window.toggleTrace = function (id, btn) {
    const el = document.getElementById(id);
    if (el) {
        const isVisible = el.style.display !== 'none';
        el.style.display = isVisible ? 'none' : 'block';
        btn.classList.toggle('expanded', !isVisible);
    }
};

// ─── Typing Indicator ───

function showTypingIndicator() {
    const div = document.createElement('div');
    div.className = 'typing-indicator';
    div.id = 'typingIndicator';
    div.innerHTML = `
        <div class="typing-dots">
            <span class="typing-dot"></span>
            <span class="typing-dot"></span>
            <span class="typing-dot"></span>
        </div>
        <span class="typing-text">Agent is thinking...</span>
    `;
    chatMessages.appendChild(div);
    scrollToBottom();
}

function removeTypingIndicator() {
    const indicator = document.getElementById('typingIndicator');
    if (indicator) indicator.remove();
}

// ─── Utility Functions ───

function scrollToBottom() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function renderMarkdown(text) {
    if (!text) return '';

    let html = escapeHtml(text);

    // Code blocks (```...```)
    html = html.replace(/```(\w*)\n?([\s\S]*?)```/g, (_, lang, code) => {
        return `<pre><code>${code.trim()}</code></pre>`;
    });

    // Inline code
    html = html.replace(/`([^`]+)`/g, '<code>$1</code>');

    // Headers
    html = html.replace(/^### (.+)$/gm, '<h3>$1</h3>');
    html = html.replace(/^## (.+)$/gm, '<h2>$1</h2>');
    html = html.replace(/^# (.+)$/gm, '<h1>$1</h1>');

    // Bold and italic
    html = html.replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>');
    html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    html = html.replace(/\*(.+?)\*/g, '<em>$1</em>');

    // Unordered lists
    html = html.replace(/^(\s*)[-*] (.+)$/gm, (_, indent, item) => {
        return `${indent}<li>${item}</li>`;
    });

    // Wrap consecutive <li> elements in <ul>
    html = html.replace(/((?:<li>.*<\/li>\n?)+)/g, '<ul>$1</ul>');

    // Ordered lists
    html = html.replace(/^\d+\. (.+)$/gm, '<li>$1</li>');
    // Wrap ordered list items (very basic detection)
    html = html.replace(/((?:<li>.*<\/li>\n?)+)/g, (match) => {
        // Check if already wrapped
        if (match.startsWith('<ul>') || match.startsWith('<ol>')) return match;
        return `<ul>${match}</ul>`;
    });

    // Horizontal rules
    html = html.replace(/^---$/gm, '<hr>');

    // Line breaks (double newline = paragraph break, single = <br>)
    html = html.replace(/\n\n/g, '<br><br>');
    html = html.replace(/\n/g, '<br>');

    // Clean up excessive <br> near block elements
    html = html.replace(/<br>\s*(<h[1-3]>)/g, '$1');
    html = html.replace(/(<\/h[1-3]>)\s*<br>/g, '$1');
    html = html.replace(/<br>\s*(<ul>)/g, '$1');
    html = html.replace(/(<\/ul>)\s*<br>/g, '$1');
    html = html.replace(/<br>\s*(<pre>)/g, '$1');
    html = html.replace(/(<\/pre>)\s*<br>/g, '$1');
    html = html.replace(/<br>\s*(<table)/g, '$1');
    html = html.replace(/(<\/table>)\s*<br>/g, '$1');

    return html;
}

function renderWelcomeMessage() {
    return `
        <div class="welcome-message">
            <div class="welcome-icon">
                <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                    <circle cx="12" cy="12" r="10"/>
                    <path d="M8 14s1.5 2 4 2 4-2 4-2"/>
                    <line x1="9" y1="9" x2="9.01" y2="9"/>
                    <line x1="15" y1="9" x2="15.01" y2="9"/>
                </svg>
            </div>
            <h3>Ready to analyze your data!</h3>
            <p>Ask me anything about your uploaded file — from simple lookups to complex analysis.</p>
            <div class="welcome-tips">
                <span class="tip">"How many rows are there?"</span>
                <span class="tip">"What are the unique values in column X?"</span>
                <span class="tip">"Summarize the data"</span>
            </div>
        </div>
    `;
}

// ─── Check Initial State ───
(async function checkStatus() {
    try {
        const response = await fetch('/api/status');
        const data = await response.json();
        if (data.has_data) {
            showChatInterface({
                file_name: 'Previously loaded data',
                tables: data.tables,
            });
        }
    } catch (e) {
        // Server not ready yet, just show upload
    }
})();
