/**
 * Spice Garden — Dashboard WebSocket Client & UI Controller
 * Real-time updates, demo simulation, and pipeline visualization
 */

class SpiceGardenDashboard {
    constructor() {
        this.ws = null;
        this.demoWs = null;
        this.stats = {};
        this.transcriptLog = [];
        this.bookings = [];
        this.activeCalls = {};
        this.latency = { stt_ms: 0, llm_ms: 0, tts_ms: 0, total_ms: 0 };
        this.pipelineStage = null;
        this.reconnectInterval = 3000;
        this.init();
    }

    init() {
        this.connectDashboardWs();
        this.fetchStats();
        this.fetchBookings();
        this.setupEventListeners();
        // Auto-refresh stats every 5 seconds
        setInterval(() => this.fetchStats(), 5000);
    }

    // ═══════════════════════════════
    // WEBSOCKET CONNECTION
    // ═══════════════════════════════

    connectDashboardWs() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws/dashboard`;
        
        this.ws = new WebSocket(wsUrl);
        
        this.ws.onopen = () => {
            console.log('📊 Dashboard WebSocket connected');
            this.updateConnectionStatus(true);
        };
        
        this.ws.onmessage = (event) => {
            const data = JSON.parse(event.data);
            this.handleDashboardEvent(data);
        };
        
        this.ws.onclose = () => {
            console.log('📊 Dashboard WebSocket disconnected, reconnecting...');
            this.updateConnectionStatus(false);
            setTimeout(() => this.connectDashboardWs(), this.reconnectInterval);
        };
        
        this.ws.onerror = (err) => {
            console.error('Dashboard WS error:', err);
        };
    }

    connectDemoWs() {
        if (this.demoWs && this.demoWs.readyState === WebSocket.OPEN) return;
        
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws/demo`;
        
        this.demoWs = new WebSocket(wsUrl);
        
        this.demoWs.onopen = () => {
            console.log('🎭 Demo WebSocket connected');
        };
        
        this.demoWs.onmessage = (event) => {
            const data = JSON.parse(event.data);
            this.handleDemoEvent(data);
        };
        
        this.demoWs.onclose = () => {
            console.log('🎭 Demo WebSocket disconnected');
        };
    }

    // ═══════════════════════════════
    // EVENT HANDLERS
    // ═══════════════════════════════

    handleDashboardEvent(data) {
        switch (data.type) {
            case 'init':
                this.bookings = data.bookings || [];
                this.activeCalls = data.active_calls || {};
                this.renderBookingsTable();
                this.updateActiveCallsCount();
                if (data.recent_logs) {
                    data.recent_logs.reverse().forEach(log => {
                        if (log.transcript) this.addTranscriptEntry(log);
                    });
                }
                break;
                
            case 'call_start':
                this.activeCalls[data.call_sid] = { status: 'connected' };
                this.updateActiveCallsCount();
                this.addSystemLog(`📞 New call connected: ${data.call_sid}`, 'info');
                this.showToast(`New call: ${data.call_sid}`, 'info');
                break;
                
            case 'call_end':
                delete this.activeCalls[data.call_sid];
                this.updateActiveCallsCount();
                const dur = data.duration ? `${Math.round(data.duration)}s` : '';
                this.addSystemLog(`📴 Call ended: ${data.call_sid} ${dur}`, 'info');
                break;
                
            case 'transcript':
                this.addTranscriptEntry({
                    type: 'user',
                    call_sid: data.call_sid,
                    transcript: data.text,
                    language: data.language,
                    stt_latency_ms: data.stt_latency_ms,
                    confidence: data.confidence
                });
                this.updateLatencyBar('stt', data.stt_latency_ms);
                break;
                
            case 'llm_response':
                this.updatePipelineStage('llm', 'done');
                this.updateLatencyBar('llm', data.llm_latency_ms);
                break;
                
            case 'pipeline_stage':
                this.updatePipelineStage(data.stage, data.status);
                break;
                
            case 'pipeline_complete':
                this.addTranscriptEntry({
                    type: 'agent',
                    call_sid: data.call_sid,
                    llm_response: data.agent_message,
                    language: data.language,
                    booking_result: data.booking_result,
                    total_latency_ms: data.latency?.total_ms
                });
                this.latency = data.latency;
                this.updateAllLatencyBars(data.latency);
                this.updatePipelineStage('done', 'done');
                break;
                
            case 'booking_success':
                this.bookings.unshift(data.booking);
                this.renderBookingsTable();
                this.addSystemLog(`✅ Booking confirmed: ${data.slot}`, 'success');
                this.showToast(`Booking confirmed: ${data.slot}`, 'success');
                this.updateDbStatus('unlocked');
                this.fetchStats();
                break;
                
            case 'booking_conflict':
                this.addSystemLog(
                    `⚠️ CONFLICT: ${data.requested_slot} taken! Alternative: ${data.alternative}`,
                    'conflict'
                );
                this.showToast(`Booking conflict! Alternative offered: ${data.alternative}`, 'error');
                this.updateDbStatus('locked');
                setTimeout(() => this.updateDbStatus('unlocked'), 2000);
                this.fetchStats();
                break;

            case 'agent_response':
                break;

            case 'bookings_update':
                this.bookings = data.bookings || [];
                this.renderBookingsTable();
                break;
        }
    }

    handleDemoEvent(data) {
        switch (data.type) {
            case 'demo_sequence_start':
                this.addSystemLog(`🎬 Demo sequence started (${data.total_steps} steps)`, 'info');
                break;
                
            case 'demo_step':
                this.addSystemLog(
                    `🎭 Demo Step ${data.step}/${data.total}: ${data.call_id} (${data.language})`,
                    'info'
                );
                break;
                
            case 'demo_result':
                // Audio playback
                if (data.audio_base64) {
                    this.playAudio(data.audio_base64);
                }
                break;
                
            case 'demo_sequence_complete':
                this.addSystemLog('🏁 Demo sequence completed!', 'success');
                this.showToast('Demo complete! Check bookings.', 'success');
                this.bookings = data.bookings || [];
                this.renderBookingsTable();
                this.fetchStats();
                break;
        }
    }

    // ═══════════════════════════════
    // API CALLS
    // ═══════════════════════════════

    async fetchStats() {
        try {
            const res = await fetch('/api/stats');
            this.stats = await res.json();
            this.renderStats();
        } catch (e) {
            console.error('Failed to fetch stats:', e);
        }
    }

    async fetchBookings() {
        try {
            const res = await fetch('/api/bookings');
            const data = await res.json();
            this.bookings = data.bookings || [];
            this.renderBookingsTable();
        } catch (e) {
            console.error('Failed to fetch bookings:', e);
        }
    }

    // ═══════════════════════════════
    // UI RENDERING
    // ═══════════════════════════════

    renderStats() {
        this.setStatValue('stat-total-bookings', this.stats.total_bookings || 0);
        this.setStatValue('stat-active-calls', this.stats.active_calls || 0);
        this.setStatValue('stat-avg-latency', this.stats.avg_latency_ms || 0, 'ms');
        this.setStatValue('stat-tamil-calls', this.stats.tamil_calls || 0);
        this.setStatValue('stat-english-calls', this.stats.english_calls || 0);
        this.setStatValue('stat-conflicts', this.stats.conflicts_handled || 0);
    }

    setStatValue(id, value, unit = '') {
        const el = document.getElementById(id);
        if (el) {
            const valueEl = el.querySelector('.stat-value');
            if (valueEl) {
                const numVal = typeof value === 'number' ? Math.round(value) : value;
                valueEl.innerHTML = `${numVal}${unit ? `<span class="stat-unit">${unit}</span>` : ''}`;
            }
        }
    }

    addTranscriptEntry(entry) {
        const container = document.getElementById('transcript-log');
        if (!container) return;

        // Remove empty state
        const empty = container.querySelector('.empty-state');
        if (empty) empty.remove();

        const div = document.createElement('div');
        const isUser = entry.type === 'user';
        const isConflict = entry.booking_result === 'conflict';
        const isSuccess = entry.booking_result === 'confirmed';

        let className = 'log-item';
        if (isUser) className += ' user-message';
        else className += ' agent-message';
        if (isConflict) className += ' conflict';
        if (isSuccess) className += ' success';

        const lang = entry.language || 'en';
        const langClass = lang === 'ta' ? 'tamil' : 'english';
        const langLabel = lang === 'ta' ? 'தமிழ்' : 'EN';
        const text = isUser ? entry.transcript : entry.llm_response;
        const sender = isUser ? '🧑 Caller' : '🤖 Anbu';
        const time = new Date().toLocaleTimeString('en-IN', { hour12: false });

        let latencyHtml = '';
        if (entry.stt_latency_ms) {
            latencyHtml = `<div class="log-latency">⚡ STT: ${Math.round(entry.stt_latency_ms)}ms</div>`;
        }
        if (entry.total_latency_ms) {
            latencyHtml = `<div class="log-latency">⚡ Total: ${Math.round(entry.total_latency_ms)}ms</div>`;
        }

        let resultIcon = '';
        if (isConflict) resultIcon = '🔒 CONFLICT';
        if (isSuccess) resultIcon = '✅ BOOKED';

        div.className = className;
        div.innerHTML = `
            <div class="log-avatar ${isUser ? 'user' : 'agent'}">${isUser ? '🧑' : '🤖'}</div>
            <div class="log-content">
                <div class="log-meta">
                    <span class="log-sender">${sender}</span>
                    <span class="log-lang ${langClass}">${langLabel}</span>
                    ${resultIcon ? `<span class="status-tag ${isConflict ? 'conflict' : 'confirmed'}">${resultIcon}</span>` : ''}
                    <span class="log-time">${time}</span>
                </div>
                <div class="log-text">${text || ''}</div>
                ${latencyHtml}
            </div>
        `;

        container.prepend(div);
        
        // Update transcript count badge
        const badge = document.getElementById('transcript-count');
        if (badge) {
            const count = container.querySelectorAll('.log-item').length;
            badge.textContent = count;
        }

        // Limit visible entries
        const items = container.querySelectorAll('.log-item');
        if (items.length > 50) items[items.length - 1].remove();
    }

    addSystemLog(message, type = 'info') {
        const container = document.getElementById('transcript-log');
        if (!container) return;

        const empty = container.querySelector('.empty-state');
        if (empty) empty.remove();

        const div = document.createElement('div');
        div.className = `log-item ${type === 'conflict' ? 'conflict' : type === 'success' ? 'success' : ''}`;
        const time = new Date().toLocaleTimeString('en-IN', { hour12: false });
        
        div.innerHTML = `
            <div class="log-avatar system">⚙️</div>
            <div class="log-content">
                <div class="log-meta">
                    <span class="log-sender">System</span>
                    <span class="log-time">${time}</span>
                </div>
                <div class="log-text">${message}</div>
            </div>
        `;
        container.prepend(div);
    }

    renderBookingsTable() {
        const tbody = document.getElementById('bookings-tbody');
        if (!tbody) return;

        if (!this.bookings.length) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="5" style="text-align:center; padding:30px; color:var(--text-muted);">
                        No bookings yet — run the demo to see them appear!
                    </td>
                </tr>
            `;
            return;
        }

        tbody.innerHTML = this.bookings.map(b => `
            <tr>
                <td><span class="slot-badge">${b.slot}</span></td>
                <td>${b.customer_name}</td>
                <td>${b.party_size} guests</td>
                <td><span class="log-lang ${b.language === 'ta' ? 'tamil' : 'english'}">${b.language === 'ta' ? 'தமிழ்' : 'EN'}</span></td>
                <td><span class="status-tag ${b.status}">${b.status === 'confirmed' ? '✅ Confirmed' : '❌ Cancelled'}</span></td>
            </tr>
        `).join('');

        // Update booking count badge
        const badge = document.getElementById('booking-count');
        if (badge) badge.textContent = this.bookings.length;
    }

    updateActiveCallsCount() {
        const count = Object.keys(this.activeCalls).length;
        this.setStatValue('stat-active-calls', count);
        
        const indicator = document.getElementById('active-call-indicator');
        if (indicator) {
            if (count > 0) {
                indicator.className = 'call-indicator active';
                indicator.innerHTML = `<div class="pulse"></div> ${count} Active Call${count > 1 ? 's' : ''}`;
            } else {
                indicator.className = 'call-indicator';
                indicator.innerHTML = 'No Active Calls';
            }
        }
    }

    updateConnectionStatus(connected) {
        const dot = document.getElementById('ws-status-dot');
        const text = document.getElementById('ws-status-text');
        if (dot) dot.className = `status-dot ${connected ? '' : 'inactive'}`;
        if (text) text.textContent = connected ? 'Live' : 'Reconnecting...';
    }

    updatePipelineStage(stage, status) {
        const stages = ['stt', 'llm', 'booking', 'tts'];
        stages.forEach(s => {
            const el = document.getElementById(`pipeline-${s}`);
            if (!el) return;
            if (s === stage) {
                el.className = `pipeline-stage ${status === 'processing' ? 'active' : 'done'}`;
            } else if (stages.indexOf(s) < stages.indexOf(stage)) {
                el.className = 'pipeline-stage done';
            }
        });
    }

    updateLatencyBar(type, value) {
        const fill = document.getElementById(`latency-fill-${type}`);
        const valueEl = document.getElementById(`latency-value-${type}`);
        if (fill) {
            const width = Math.min((value / 2000) * 100, 100);
            fill.style.width = `${width}%`;
        }
        if (valueEl) {
            valueEl.textContent = `${Math.round(value)} ms`;
            if (window.LATENCY_TARGET && value > window.LATENCY_TARGET && type === 'total') {
                valueEl.style.color = 'var(--accent-danger)';
            } else {
                valueEl.style.color = 'var(--text-primary)';
            }
        }
    }

    updateAllLatencyBars(latency) {
        if (latency.stt_ms) this.updateLatencyBar('stt', latency.stt_ms);
        if (latency.llm_ms) this.updateLatencyBar('llm', latency.llm_ms);
        if (latency.tts_ms) this.updateLatencyBar('tts', latency.tts_ms);
        if (latency.total_ms) this.updateLatencyBar('total', latency.total_ms);
    }

    updateDbStatus(status) {
        const el = document.getElementById('db-status');
        if (!el) return;
        el.className = `db-status ${status}`;
        el.innerHTML = status === 'locked' 
            ? `<span class="lock-icon">🔒</span> DB Locked (writing)`
            : `<span class="lock-icon">🔓</span> DB Available`;
    }

    // ═══════════════════════════════
    // DEMO ACTIONS
    // ═══════════════════════════════

    sendDemoMessage() {
        const input = document.getElementById('demo-text-input');
        const langSelect = document.getElementById('demo-lang-select');
        const callerSelect = document.getElementById('demo-caller-select');
        
        if (!input || !input.value.trim()) return;
        
        this.connectDemoWs();
        
        // Wait for connection
        const sendMsg = () => {
            this.demoWs.send(JSON.stringify({
                action: 'simulate_call',
                call_id: callerSelect ? callerSelect.value : 'demo_caller',
                text: input.value.trim(),
                language: langSelect ? langSelect.value : 'en'
            }));
            input.value = '';
        };
        
        if (this.demoWs.readyState === WebSocket.OPEN) {
            sendMsg();
        } else {
            this.demoWs.addEventListener('open', sendMsg, { once: true });
        }
    }

    runFullDemo() {
        this.connectDemoWs();
        
        const send = () => {
            this.demoWs.send(JSON.stringify({
                action: 'simulate_demo_sequence'
            }));
        };
        
        if (this.demoWs.readyState === WebSocket.OPEN) {
            send();
        } else {
            this.demoWs.addEventListener('open', send, { once: true });
        }
        
        this.showToast('🎬 Running full demo sequence...', 'info');
    }

    // ═══════════════════════════════
    // UTILITIES
    // ═══════════════════════════════

    playAudio(base64Data) {
        if (!base64Data) return;
        try {
            const audio = new Audio(`data:audio/mp3;base64,${base64Data}`);
            audio.volume = 0.8;
            audio.play().catch(e => console.log('Audio playback blocked:', e));
        } catch (e) {
            console.error('Audio playback error:', e);
        }
    }

    showToast(message, type = 'info') {
        let container = document.getElementById('toast-container');
        if (!container) {
            container = document.createElement('div');
            container.id = 'toast-container';
            container.className = 'toast-container';
            document.body.appendChild(container);
        }

        const toast = document.createElement('div');
        toast.className = `toast ${type}`;
        toast.textContent = message;
        container.prepend(toast);

        setTimeout(() => {
            toast.style.animation = 'toast-out 300ms ease-in forwards';
            setTimeout(() => toast.remove(), 300);
        }, 4000);
    }

    setupEventListeners() {
        // Demo text input enter key
        const input = document.getElementById('demo-text-input');
        if (input) {
            input.addEventListener('keypress', (e) => {
                if (e.key === 'Enter') this.sendDemoMessage();
            });
        }
    }
}

// Initialize on DOM load
document.addEventListener('DOMContentLoaded', () => {
    window.dashboard = new SpiceGardenDashboard();
});
