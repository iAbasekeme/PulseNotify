(function () {
    const config = window.PULSENOTIFY_CONFIG;
    if (!config) return;

    const state = {
        notifications: [],
        unreadCount: 0,
        totalCount: 0,
        filter: 'all',
        level: '',
        socket: null,
        reconnectAttempts: 0,
    };

    // DOM elements
    const listEl = document.getElementById('notification-list');
    const dropdownListEl = document.getElementById('dropdown-list');
    const navBadgeEl = document.getElementById('nav-unread-badge');
    const summaryUnreadEl = document.getElementById('summary-unread');
    const summaryTotalEl = document.getElementById('summary-total');
    const wsStatusEl = document.getElementById('ws-status');
    const bellBtn = document.getElementById('bell-button');
    const bellDropdown = document.getElementById('bell-dropdown');
    const levelFilterEl = document.getElementById('level-filter');
    const toastContainer = document.getElementById('toast-container');
    const sendForm = document.getElementById('send-form');
    const feedbackEl = document.getElementById('composer-feedback');

    const PRESETS = {
        deploy: {
            title: 'Production deploy succeeded',
            message: 'Release v2.4.1 is live across all regions with zero errors.',
            level: 'success',
            category: 'system',
        },
        mention: {
            title: 'You were mentioned in #product-launch',
            message: 'Can you review the final notification copy before 4 PM?',
            level: 'info',
            category: 'mention',
        },
        warning: {
            title: 'API rate limit approaching 85%',
            message: 'Your workspace has used 85,000 of 100,000 monthly requests.',
            level: 'warning',
            category: 'alert',
        },
        error: {
            title: 'Webhook delivery failed',
            message: 'Endpoint https://api.example.com/hooks returned HTTP 503 after 3 retries.',
            level: 'error',
            category: 'alert',
        },
    };

    function escapeHtml(str) {
        const div = document.createElement('div');
        div.textContent = str == null ? '' : String(str);
        return div.innerHTML;
    }

    function timeAgo(isoString) {
        if (!isoString) return 'just now';
        const diffSec = Math.max(0, Math.floor((Date.now() - new Date(isoString).getTime()) / 1000));
        if (diffSec < 10) return 'just now';
        if (diffSec < 60) return `${diffSec}s ago`;
        const diffMin = Math.floor(diffSec / 60);
        if (diffMin < 60) return `${diffMin}m ago`;
        const diffHr = Math.floor(diffMin / 60);
        if (diffHr < 24) return `${diffHr}h ago`;
        const diffDay = Math.floor(diffHr / 24);
        return `${diffDay}d ago`;
    }

    async function apiFetch(url, options = {}) {
        const headers = Object.assign(
            {
                'X-CSRFToken': config.csrfToken,
                'Accept': 'application/json',
            },
            options.headers || {}
        );
        if (options.body && typeof options.body === 'object') {
            headers['Content-Type'] = 'application/json';
            options.body = JSON.stringify(options.body);
        }
        const resp = await fetch(url, Object.assign({}, options, { headers }));
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) {
            throw new Error(data.error || `Request failed (${resp.status})`);
        }
        return data;
    }

    function updateCounters(unreadCount, totalCount) {
        if (typeof unreadCount === 'number') {
            state.unreadCount = unreadCount;
        }
        if (typeof totalCount === 'number') {
            state.totalCount = totalCount;
        }
        if (navBadgeEl) {
            navBadgeEl.textContent = state.unreadCount > 99 ? '99+' : String(state.unreadCount);
            navBadgeEl.classList.toggle('hidden', state.unreadCount <= 0);
        }
        if (summaryUnreadEl) summaryUnreadEl.textContent = String(state.unreadCount);
        if (summaryTotalEl) summaryTotalEl.textContent = String(state.totalCount);
    }

    function showToast(notification) {
        if (!toastContainer) return;
        const toast = document.createElement('div');
        toast.className = `toast level-${escapeHtml(notification.level || 'info')}`;
        toast.innerHTML = `
            <div class="toast-title">${escapeHtml(notification.title)}</div>
            <div class="toast-msg">${escapeHtml(notification.message)}</div>
        `;
        toastContainer.prepend(toast);
        setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transition = 'opacity 0.25s ease';
            setTimeout(() => toast.remove(), 260);
        }, 4500);
    }

    function renderDropdown() {
        if (!dropdownListEl) return;
        const recent = state.notifications.slice(0, 6);
        if (!recent.length) {
            dropdownListEl.innerHTML = '<p class="empty-mini">No notifications yet.</p>';
            return;
        }
        dropdownListEl.innerHTML = recent
            .map(
                (n) => `
                <div class="dropdown-item ${n.is_read ? '' : 'unread'}" data-id="${n.id}">
                    <div class="dropdown-item-title">${escapeHtml(n.title)}</div>
                    <div class="dropdown-item-msg">${escapeHtml(n.message)}</div>
                </div>
            `
            )
            .join('');
    }

    function renderList() {
        if (!listEl) return;
        if (!state.notifications.length) {
            listEl.innerHTML = '<div class="empty-state">No notifications match this filter.</div>';
            renderDropdown();
            return;
        }

        listEl.innerHTML = state.notifications
            .map((n) => {
                const actionLink = n.action_url
                    ? `<a href="${escapeHtml(n.action_url)}" target="_blank" rel="noopener noreferrer">Open link ↗</a>`
                    : '';
                return `
                    <article class="notif-item level-${escapeHtml(n.level)} ${n.is_read ? 'read' : 'unread'}" data-id="${n.id}">
                        <div class="notif-top">
                            <div class="notif-title-row">
                                ${n.is_read ? '' : '<span class="unread-dot" title="Unread"></span>'}
                                <span class="notif-title">${escapeHtml(n.title)}</span>
                                <span class="pill pill-${escapeHtml(n.level)}">${escapeHtml(n.level)}</span>
                                <span class="pill">${escapeHtml(n.category)}</span>
                            </div>
                            <span class="muted">${timeAgo(n.created_at)}</span>
                        </div>
                        <p class="notif-message">${escapeHtml(n.message)}</p>
                        <div class="notif-meta">
                            <span>From <strong>${escapeHtml(n.actor || 'System')}</strong></span>
                            <div class="notif-actions">
                                ${actionLink}
                                <button type="button" class="link-btn js-toggle-read" data-id="${n.id}" data-next-read="${n.is_read ? 'false' : 'true'}">
                                    ${n.is_read ? 'Mark unread' : 'Mark read'}
                                </button>
                                <button type="button" class="link-btn link-btn-danger js-delete" data-id="${n.id}">
                                    Delete
                                </button>
                            </div>
                        </div>
                    </article>
                `;
            })
            .join('');

        renderDropdown();
    }

    async function loadNotifications() {
        const params = new URLSearchParams({ filter: state.filter });
        if (state.level) params.set('level', state.level);
        try {
            const data = await apiFetch(`${config.endpoints.list}?${params.toString()}`);
            state.notifications = data.notifications || [];
            updateCounters(data.unread_count, data.total_count);
            renderList();
        } catch (err) {
            if (listEl) {
                listEl.innerHTML = `<div class="empty-state">Failed to load notifications: ${escapeHtml(err.message)}</div>`;
            }
        }
    }

    async function toggleRead(id, isRead) {
        const url = config.endpoints.readTemplate.replace('__ID__', id);
        const data = await apiFetch(url, {
            method: 'POST',
            body: { is_read: isRead },
        });
        updateCounters(data.unread_count);
        await loadNotifications();
    }

    async function deleteNotification(id) {
        const url = config.endpoints.deleteTemplate.replace('__ID__', id);
        const data = await apiFetch(url, { method: 'DELETE' });
        updateCounters(data.unread_count);
        await loadNotifications();
    }

    async function markAllRead() {
        await apiFetch(config.endpoints.readAll, { method: 'POST' });
        updateCounters(0);
        await loadNotifications();
    }

    async function clearRead() {
        await apiFetch(config.endpoints.clearRead, { method: 'POST' });
        await loadNotifications();
    }

    function setWsStatus(mode, label) {
        if (!wsStatusEl) return;
        wsStatusEl.className = `ws-pill ws-${mode}`;
        const labelEl = wsStatusEl.querySelector('.ws-label');
        if (labelEl) labelEl.textContent = label;
    }

    function connectWebSocket() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws/notifications/`;
        setWsStatus('connecting', 'Connecting');

        const socket = new WebSocket(wsUrl);
        state.socket = socket;

        socket.onopen = () => {
            state.reconnectAttempts = 0;
            setWsStatus('connected', 'Live');
        };

        socket.onmessage = (event) => {
            let payload;
            try {
                payload = JSON.parse(event.data);
            } catch {
                return;
            }

            if (typeof payload.unread_count === 'number') {
                updateCounters(payload.unread_count);
            }

            if (payload.event === 'notification.new' && payload.notification) {
                showToast(payload.notification);
                loadNotifications();
            } else if (
                payload.event === 'notification.updated' ||
                payload.event === 'notification.read_all' ||
                payload.event === 'notification.deleted'
            ) {
                loadNotifications();
            }
        };

        socket.onclose = () => {
            setWsStatus('disconnected', 'Reconnecting');
            const delay = Math.min(1000 * Math.pow(2, state.reconnectAttempts), 15000);
            state.reconnectAttempts += 1;
            setTimeout(connectWebSocket, delay);
        };

        socket.onerror = () => {
            socket.close();
        };
    }

    // Event Listeners
    document.querySelectorAll('.tab[data-filter]').forEach((btn) => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.tab[data-filter]').forEach((t) => t.classList.remove('active'));
            btn.classList.add('active');
            state.filter = btn.dataset.filter;
            loadNotifications();
        });
    });

    if (levelFilterEl) {
        levelFilterEl.addEventListener('change', () => {
            state.level = levelFilterEl.value;
            loadNotifications();
        });
    }

    if (listEl) {
        listEl.addEventListener('click', (e) => {
            const toggleBtn = e.target.closest('.js-toggle-read');
            if (toggleBtn) {
                toggleRead(toggleBtn.dataset.id, toggleBtn.dataset.nextRead === 'true');
                return;
            }
            const delBtn = e.target.closest('.js-delete');
            if (delBtn) {
                deleteNotification(delBtn.dataset.id);
            }
        });
    }

    if (bellBtn && bellDropdown) {
        bellBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            const isHidden = bellDropdown.classList.toggle('hidden');
            bellBtn.setAttribute('aria-expanded', String(!isHidden));
        });

        document.addEventListener('click', (e) => {
            if (!bellDropdown.contains(e.target) && !bellBtn.contains(e.target)) {
                bellDropdown.classList.add('hidden');
                bellBtn.setAttribute('aria-expanded', 'false');
            }
        });
    }

    if (dropdownListEl) {
        dropdownListEl.addEventListener('click', (e) => {
            const item = e.target.closest('.dropdown-item[data-id]');
            if (item) {
                toggleRead(item.dataset.id, true);
            }
        });
    }

    const markAllBtn = document.getElementById('btn-mark-all-read');
    if (markAllBtn) markAllBtn.addEventListener('click', markAllRead);

    const dropdownReadAllBtn = document.getElementById('dropdown-read-all');
    if (dropdownReadAllBtn) dropdownReadAllBtn.addEventListener('click', markAllRead);

    const clearReadBtn = document.getElementById('btn-clear-read');
    if (clearReadBtn) clearReadBtn.addEventListener('click', clearRead);

    document.querySelectorAll('.chip[data-preset]').forEach((chip) => {
        chip.addEventListener('click', () => {
            const preset = PRESETS[chip.dataset.preset];
            if (!preset) return;
            document.getElementById('send-title').value = preset.title;
            document.getElementById('send-message').value = preset.message;
            document.getElementById('send-level').value = preset.level;
            document.getElementById('send-category').value = preset.category;
        });
    });

    if (sendForm) {
        sendForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            feedbackEl.classList.add('hidden');

            const payload = {
                recipient: document.getElementById('send-recipient').value,
                title: document.getElementById('send-title').value,
                message: document.getElementById('send-message').value,
                level: document.getElementById('send-level').value,
                category: document.getElementById('send-category').value,
                action_url: document.getElementById('send-action-url').value,
            };

            try {
                const res = await apiFetch(config.endpoints.send, {
                    method: 'POST',
                    body: payload,
                });
                feedbackEl.textContent = `Sent to ${res.sent_count} recipient${res.sent_count === 1 ? '' : 's'}.`;
                feedbackEl.className = 'feedback feedback-success';
                sendForm.reset();
            } catch (err) {
                feedbackEl.textContent = err.message;
                feedbackEl.className = 'feedback feedback-error';
            }
        });
    }

    // Boot
    loadNotifications();
    connectWebSocket();
})();
