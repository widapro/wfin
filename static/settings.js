// Settings page JavaScript

// Assets (Copied from app.js)
const BANK_ASSETS = {
    'CHASE': { logo: 'https://www.google.com/s2/favicons?domain=chase.com&sz=128', name: 'Chase' },
    'CITI': { logo: 'https://www.google.com/s2/favicons?domain=citi.com&sz=128', name: 'Citibank' },
    'BOFA': { logo: 'https://www.google.com/s2/favicons?domain=bankofamerica.com&sz=128', name: 'Bank of America' },
    'AMEX': { logo: 'https://www.google.com/s2/favicons?domain=americanexpress.com&sz=128', name: 'American Express' },
    'WELLS': { logo: 'https://www.google.com/s2/favicons?domain=wellsfargo.com&sz=128', name: 'Wells Fargo' },
    'DISCOVER': { logo: 'https://www.google.com/s2/favicons?domain=discover.com&sz=128', name: 'Discover' },
    'CAPITAL ONE': { logo: 'https://www.google.com/s2/favicons?domain=capitalone.com&sz=128', name: 'Capital One' },
    'FIDELITY': { logo: 'https://www.google.com/s2/favicons?domain=fidelity.com&sz=128', name: 'Fidelity' },
    'USAA': { logo: 'https://www.google.com/s2/favicons?domain=usaa.com&sz=128', name: 'USAA' },
    'PAYPAL': { logo: 'https://www.google.com/s2/favicons?domain=paypal.com&sz=128', name: 'PayPal' },
    'VENMO': { logo: 'https://www.google.com/s2/favicons?domain=venmo.com&sz=128', name: 'Venmo' },
    'SOFI': { logo: 'https://www.google.com/s2/favicons?domain=sofi.com&sz=128', name: 'SoFi' },
    'SIMPLEFIN': { logo: 'https://www.google.com/s2/favicons?domain=simplefin.org&sz=128', name: 'SimpleFIN' }
};

function getBankInfo(bankCode) {
    if (!bankCode) return { logo: '', name: 'Unknown' };
    const code = bankCode.toUpperCase();
    if (BANK_ASSETS[code]) return BANK_ASSETS[code];
    return {
        logo: `https://ui-avatars.com/api/?name=${code}&background=random&color=fff&size=64`,
        name: bankCode
    };
}

document.addEventListener('DOMContentLoaded', () => {
    loadSimpleFINSettings();
    loadAppSettings();
    loadAccounts();
    setupForms();
});

function setupForms() {
    document.getElementById('simplefin-settings-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        await saveSimpleFINSettings();
    });

    document.getElementById('app-settings-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        await saveAppSettings();
    });
}

async function loadSimpleFINSettings() {
    try {
        const response = await fetch('/api/settings/simplefin');
        if (!response.ok) throw new Error('Failed to load settings');
        const settings = await response.json();
        updateStatus(settings);
    } catch (error) {
        console.error('Error loading SimpleFIN settings:', error);
        showMessage('Failed to load SimpleFIN settings', 'error');
    }
}

async function loadAppSettings() {
    try {
        const response = await fetch('/api/settings/app');
        if (!response.ok) throw new Error('Failed to load settings');
        const settings = await response.json();
        document.getElementById('collection_interval').value = settings.collection_interval_hours || 24;
        document.getElementById('log_level').value = settings.log_level || 'INFO';
        document.getElementById('initial_sync_months').value = settings.initial_sync_months || 3;
    } catch (error) {
        console.error('Error loading app settings:', error);
        showMessage('Failed to load app settings', 'error');
    }
}

async function saveSimpleFINSettings() {
    const accessUrl = document.getElementById('simplefin_access_url').value.trim();
    if (!accessUrl) {
        showMessage('Please enter your SimpleFIN Setup Token', 'warning');
        return;
    }
    try {
        showMessage('Processing... This may take a moment.', 'info');
        const response = await fetch('/api/settings/simplefin', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ access_url: accessUrl })
        });
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Failed to save settings');
        }
        const result = await response.json();
        showMessage(result.message || 'SimpleFIN configured successfully!', 'success');
        document.getElementById('simplefin_access_url').value = '';
        setTimeout(() => loadSimpleFINSettings(), 1000);
    } catch (error) {
        console.error('Error saving settings:', error);
        showMessage(error.message, 'error');
    }
}

async function saveAppSettings() {
    const form = document.getElementById('app-settings-form');
    const formData = new FormData(form);
    const settings = {};
    for (let [key, value] of formData.entries()) {
        if (key === 'collection_interval_hours' || key === 'initial_sync_months') {
            settings[key] = parseInt(value);
        } else {
            settings[key] = value;
        }
    }
    try {
        const response = await fetch('/api/settings/app', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(settings)
        });
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Failed to save settings');
        }
        const result = await response.json();
        showMessage(result.message || 'Settings saved successfully!', 'success');
    } catch (error) {
        console.error('Error saving settings:', error);
        showMessage(error.message, 'error');
    }
}

function updateStatus(settings) {
    const statusDiv = document.getElementById('simplefin-status');
    if (settings.is_configured) {
        statusDiv.className = 'status-banner success';
        statusDiv.innerHTML = `<strong>✅ SimpleFIN Configured</strong><p>Your SimpleFIN access is set up and ready to sync transactions.</p>`;
    } else {
        statusDiv.className = 'status-banner warning';
        statusDiv.innerHTML = `<strong>⚠️ SimpleFIN Not Configured</strong><p>Please enter your SimpleFIN Access URL to start syncing transactions.</p>`;
    }
}

function showMessage(message, type = 'info') {
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    document.body.appendChild(toast);
    setTimeout(() => toast.classList.add('show'), 10);
    setTimeout(() => {
        toast.classList.remove('show');
        setTimeout(() => toast.remove(), 300);
    }, 4000);
}

// --- Account Management Functions ---

async function loadAccounts() {
    const list = document.getElementById('accounts-list');
    const loader = document.getElementById('accounts-loading');

    loader.style.display = 'block';

    try {
        const response = await fetch('/api/accounts');
        if (!response.ok) throw new Error('Failed to load accounts');

        const accounts = await response.json();

        list.innerHTML = '';
        list.classList.remove('accounts-grid');

        if (accounts.length === 0) {
            list.innerHTML = '<div style="grid-column: 1/-1; text-align: center; color: #666; padding: 20px;">No accounts found. Use "Refresh" on the main page to sync data first.</div>';
        } else {
            const groups = {};
            accounts.forEach(acc => {
                const org = acc.org_name || 'Unknown Bank';
                if (!groups[org]) groups[org] = [];
                groups[org].push(acc);
            });

            Object.keys(groups).sort().forEach(org => {
                const groupSection = document.createElement('div');
                groupSection.className = 'bank-group';

                const firstAcc = groups[org][0];
                const info = getBankInfo(firstAcc.normalized_bank);

                groupSection.innerHTML = `
                    <div class="bank-group-title">
                        <img src="${info.logo}" class="bank-icon-header" onerror="this.style.display='none'">
                        ${escapeHtml(org)}
                    </div>
                    <div class="accounts-grid"></div>
                `;

                const grid = groupSection.querySelector('.accounts-grid');
                groups[org].forEach(acc => {
                    grid.appendChild(renderAccountCard(acc));
                });

                list.appendChild(groupSection);
            });
        }
    } catch (error) {
        console.error('Error loading accounts:', error);
        showMessage('Failed to load accounts', 'error');
    } finally {
        loader.style.display = 'none';
    }
}

function renderAccountCard(acc) {
    const div = document.createElement('div');
    div.className = `account-card ${!acc.is_visible ? 'hidden-account' : ''}`;
    div.id = `card-${acc.id}`;

    const bal = acc.balance !== null ? acc.balance : 0;
    const balanceClass = bal >= 0 ? 'balance-positive' : 'balance-negative';
    const balanceText = bal !== null ? '$' + bal.toLocaleString('en-US', { minimumFractionDigits: 2 }) : '-.--';

    const info = getBankInfo(acc.normalized_bank);

    div.innerHTML = `
        <div class="account-header">
            <div class="account-info">
                <div class="account-meta" style="margin-bottom: 4px; display: flex; align-items: center;">
                    <span class="account-mask" style="margin-right: 8px;">•••• ${escapeHtml(acc.mask)}</span>
                    <span class="account-badge">
                        <img src="${info.logo}" class="bank-icon" onerror="this.style.display='none'">
                        ${escapeHtml(acc.normalized_bank)}
                    </span>
                </div>
            </div>
            <div class="${balanceClass}" style="font-weight: 500; font-size: 1.1em;">
                ${balanceText}
            </div>
        </div>
        
        <div class="account-form">
            <div class="account-input-group">
                <label>Display Name</label>
                <input type="text" 
                       id="name-${acc.id}" 
                       value="${escapeHtml(acc.custom_name || acc.original_name)}" 
                       placeholder="${escapeHtml(acc.original_name)}">
            </div>
            
            <div class="account-footer">
                <div style="display: flex; align-items: center;">
                    <label class="toggle-switch">
                        <input type="checkbox" id="visible-${acc.id}" ${acc.is_visible ? 'checked' : ''}>
                        <span class="slider"></span>
                    </label>
                    <span id="label-visible-${acc.id}" style="font-size: 0.9em; color: #5f6368;">${acc.is_visible ? 'Visible' : 'Hidden'}</span>
                </div>
                
                <button class="save-account-btn" onclick="saveAccount('${acc.id}')">Update</button>
            </div>
        </div>
    `;

    div.querySelector(`#visible-${acc.id}`).addEventListener('change', async (e) => {
        const span = div.querySelector(`#label-visible-${acc.id}`);
        span.textContent = e.target.checked ? 'Visible' : 'Hidden';
        if (e.target.checked) div.classList.remove('hidden-account');
        else div.classList.add('hidden-account');
        await saveAccount(acc.id, true);
    });

    return div;
}

async function saveAccount(id, silent = false) {
    const nameInput = document.getElementById(`name-${id}`);
    const visibleInput = document.getElementById(`visible-${id}`);
    const btn = document.querySelector(`#card-${id} .save-account-btn`);

    const customName = nameInput.value.trim();
    const isVisible = visibleInput.checked;

    const originalText = btn.textContent;
    if (!silent) {
        btn.textContent = 'Saving...';
        btn.disabled = true;
    }

    try {
        const response = await fetch(`/api/accounts/${id}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                custom_name: customName || null,
                is_visible: isVisible
            })
        });

        if (!response.ok) throw new Error('Update failed');

        if (!silent) showMessage('Account settings updated', 'success');

    } catch (error) {
        console.error('Error saving account:', error);
        showMessage('Failed to update account', 'error');
    } finally {
        if (!silent) {
            btn.textContent = originalText;
            btn.disabled = false;
        }
    }
}

function escapeHtml(unsafe) {
    if (!unsafe) return "";
    return String(unsafe)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function switchTab(tabId) {
    document.querySelectorAll('.settings-nav-item').forEach(btn => btn.classList.remove('active'));
    document.getElementById(`nav-${tabId}`).classList.add('active');
    document.querySelectorAll('.settings-view').forEach(view => view.classList.remove('active'));
    document.getElementById(`view-${tabId}`).classList.add('active');
    if (tabId === 'accounts') {
        loadAccounts();
    } else if (tabId === 'rules') {
        loadRules();
    }
}

// --- Categorization Rules Functions ---

async function loadRules() {
    const loader = document.getElementById('rules-loading');
    const tbody = document.getElementById('rules-tbody');

    if (!loader || !tbody) return;

    loader.style.display = 'block';

    try {
        const response = await fetch('/api/rules');
        if (!response.ok) throw new Error('Failed to load rules');

        const data = await response.json();
        const rules = data.rules;

        tbody.innerHTML = '';

        if (rules.length === 0) {
            tbody.innerHTML = '<tr><td colspan="4" style="text-align:center; padding: 20px; color: #666;">No custom rules defined yet. Create rules from the Transaction Details modal.</td></tr>';
        } else {
            rules.forEach(rule => {
                const tr = document.createElement('tr');
                tr.id = `rule-row-${rule.id}`;
                // Fixed innerHTML using single backticks
                const dirLabel = rule.direction === 'expense' ? '📤 Expense' :
                    rule.direction === 'income' ? '📥 Income' : '↔️ Both';
                tr.innerHTML = `
                    <td style="padding: 12px; border-bottom: 1px solid #eee;">
                        <a href="javascript:void(0)" onclick="openRuleEditor(${rule.id}, '${escapeHtml(rule.pattern.replace(/'/g, "\\\\'"))}', '${escapeHtml(rule.category)}', '${rule.direction || 'both'}')" class="rule-pattern-link" style="font-family: monospace; text-decoration: none; color: #1a73e8; background: #e8f0fe; padding: 2px 6px; border-radius: 4px;">
                            ${escapeHtml(rule.pattern)}
                        </a>
                        <span style="font-size: 0.75rem; color: #666; margin-left: 8px;">${dirLabel}</span>
                    </td>
                    <td style="padding: 12px; border-bottom: 1px solid #eee;">
                        <span class="category-badge">${escapeHtml(rule.category)}</span>
                    </td>
                    <td style="padding: 12px; border-bottom: 1px solid #eee; text-align: center;">
                        <label class="toggle-switch">
                            <input type="checkbox" ${rule.is_active ? 'checked' : ''} onchange="toggleRule(${rule.id}, this.checked)">
                            <span class="slider"></span>
                        </label>
                    </td>
                    <td style="padding: 12px; border-bottom: 1px solid #eee; text-align: right;">
                        <button onclick="applyRule(${rule.id})" class="btn-small" style="margin-right: 8px;" title="Run rule on existing transactions">Run Now</button>
                        <button onclick="deleteRule(${rule.id})" class="btn-small" style="background-color: #dc3545;" title="Delete Rule">Delete</button>
                    </td>
                `;
                tbody.appendChild(tr);
            });
        }
    } catch (error) {
        console.error('Error loading rules:', error);
        showMessage('Failed to load rules', 'error');
    } finally {
        if (loader) loader.style.display = 'none';
    }
}

async function toggleRule(ruleId, isActive) {
    try {
        const response = await fetch(`/api/rules/${ruleId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ is_active: isActive })
        });
        if (!response.ok) throw new Error('Failed to update rule');
        showMessage(`Rule ${isActive ? 'enabled' : 'disabled'}`, 'success');
    } catch (error) {
        console.error('Error toggling rule:', error);
        showMessage('Failed to update rule status', 'error');
        loadRules(); // Revert UI
    }
}

// Open Editor/Preview Modal
function openRuleEditor(ruleId, pattern, category, direction) {
    const modal = document.getElementById('rulePreviewModal');
    const input = document.getElementById('preview-pattern-input');
    const ruleIdInput = document.getElementById('preview-rule-id');
    const categorySelect = document.getElementById('preview-category-select');
    const directionSelect = document.getElementById('preview-direction-select');
    const resultsDiv = document.getElementById('preview-results');

    if (!modal || !input) return;

    input.value = pattern;
    ruleIdInput.value = ruleId || '';
    if (categorySelect) categorySelect.value = category || '';
    if (directionSelect) directionSelect.value = direction || 'both';
    resultsDiv.innerHTML = '<div style="text-align: center; padding: 20px; color: #666;">Click "Test Matches" to preview.</div>';

    modal.classList.add('active');

    // Auto-preview on open
    previewPattern(pattern);
}

// Bind events for the modal
document.addEventListener('DOMContentLoaded', () => {
    // ... possibly other inits ...
    const testBtn = document.getElementById('preview-test-btn');
    if (testBtn) {
        testBtn.addEventListener('click', () => {
            const pattern = document.getElementById('preview-pattern-input').value;
            previewPattern(pattern);
        });
    }

    const saveBtn = document.getElementById('preview-save-btn');
    if (saveBtn) {
        saveBtn.addEventListener('click', async () => {
            const ruleId = document.getElementById('preview-rule-id').value;
            const pattern = document.getElementById('preview-pattern-input').value;
            const category = document.getElementById('preview-category-select').value;
            const direction = document.getElementById('preview-direction-select').value;
            if (!ruleId) return; // Should not happen for edit mode

            await updateRulePattern(ruleId, pattern, category, direction);
        });
    }
});

async function previewPattern(pattern) {
    const resultsDiv = document.getElementById('preview-results');
    if (!resultsDiv) return;

    if (!pattern) {
        resultsDiv.innerHTML = '<div style="text-align: center; padding: 20px; color: red;">Please enter a pattern</div>';
        return;
    }

    resultsDiv.innerHTML = '<div style="text-align: center; padding: 20px;">Searching transactions...</div>';

    try {
        const response = await fetch('/api/rules/preview', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ pattern: pattern })
        });

        if (!response.ok) throw new Error('Failed to preview rule');

        const data = await response.json();

        if (data.matches.length === 0) {
            resultsDiv.innerHTML = '<div style="text-align: center; padding: 20px; color: #666;">No recent transactions match this pattern.</div>';
        } else {
            let html = `
                <div style="margin-bottom: 10px; font-weight: 500;">Found ${data.count} matches in last 2000 transactions:</div>
                <table style="width: 100%; border-collapse: collapse; font-size: 0.9rem;">
                    <thead>
                        <tr style="background: #f5f5f5;">
                            <th style="text-align: left; padding: 8px;">Date</th>
                            <th style="text-align: left; padding: 8px;">Description</th>
                            <th style="text-align: right; padding: 8px;">Amount</th>
                            <th style="text-align: left; padding: 8px;">Current Cat.</th>
                        </tr>
                    </thead>
                    <tbody>
            `;

            data.matches.slice(0, 50).forEach(t => {
                const amountClass = t.amount >= 0 ? 'balance-positive' : 'balance-negative';
                html += `
                    <tr style="border-bottom: 1px solid #eee;">
                        <td style="padding: 8px;">${new Date(t.date).toLocaleDateString()}</td>
                        <td style="padding: 8px;">${escapeHtml(t.description)}</td>
                        <td style="padding: 8px; text-align: right;" class="${amountClass}">${new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(t.amount)}</td>
                        <td style="padding: 8px;">${escapeHtml(t.current_category || '-')}</td>
                    </tr>
                `;
            });

            if (data.matches.length > 50) {
                html += `<tr><td colspan="4" style="text-align: center; padding: 10px; color: #666;">...and ${data.matches.length - 50} more...</td></tr>`;
            }

            html += '</tbody></table>';
            resultsDiv.innerHTML = html;
        }

    } catch (error) {
        console.error('Preview error:', error);
        resultsDiv.innerHTML = `<div style="text-align: center; padding: 20px; color: red;">Error: ${error.message}</div>`;
    }
}

async function updateRulePattern(ruleId, newPattern, newCategory, newDirection) {
    try {
        const updates = { pattern: newPattern };
        if (newCategory) updates.category = newCategory;
        if (newDirection) updates.direction = newDirection;

        const response = await fetch(`/api/rules/${ruleId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(updates)
        });

        if (!response.ok) throw new Error('Failed to update rule');

        showMessage('Rule updated successfully', 'success');
        closeRuleModal();
        loadRules();
    } catch (error) {
        console.error('Error updating rule:', error);
        showMessage('Failed to update rule', 'error');
    }
}

function closeRuleModal() {
    const modal = document.getElementById('rulePreviewModal');
    if (modal) modal.classList.remove('active');
}

// ESC key to close rule modal
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        const modal = document.getElementById('rulePreviewModal');
        if (modal && modal.classList.contains('active')) {
            closeRuleModal();
        }
    }
});

async function applyRule(ruleId) {
    if (!confirm('Apply this rule to all existing matches? This will update their category.')) return;

    try {
        const response = await fetch(`/api/rules/${ruleId}/apply`, {
            method: 'POST'
        });
        if (!response.ok) throw new Error('Failed to apply rule');

        const result = await response.json();
        showMessage(`Rule applied! Updated ${result.updated_count} transactions.`, 'success');
    } catch (error) {
        console.error('Error applying rule:', error);
        showMessage('Failed to apply rule', 'error');
    }
}

async function deleteRule(ruleId) {
    if (!confirm('Are you sure you want to delete this rule?')) return;

    try {
        const response = await fetch(`/api/rules/${ruleId}`, {
            method: 'DELETE'
        });
        if (!response.ok) throw new Error('Failed to delete rule');

        showMessage('Rule deleted', 'success');
        // Remove from DOM
        const row = document.getElementById(`rule-row-${ruleId}`);
        if (row) row.remove();

        // If empty, reload to show empty state
        const tbody = document.getElementById('rules-tbody');
        if (tbody.children.length === 0) loadRules();

    } catch (error) {
        console.error('Error deleting rule:', error);
        showMessage('Failed to delete rule', 'error');
    }
}
