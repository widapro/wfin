// API endpoints
const API_BASE = '';
const REFRESH_INTERVAL = 60000; // 60 seconds

// Assets using Google Favicons (more reliable)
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

// State
let allTransactions = [];
let filteredTransactions = [];
let currentSort = { field: 'date', ascending: false };
let currentPeriod = 'current'; // current, 3months, ytd, custom
let currentBankFilter = '';
let currentAccountFilter = '';

let customStartDate = null;
let customEndDate = null;
let availableMonths = [];

// Filter bar state
let filterBarState = {
    date: '',
    bank: '',
    account: '',
    description: '',
    amount: '',
    category: ''
};

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    setupEventListeners();

    // Load metadata then transactions
    loadMetadata().then(() => {
        initDatePicker();

        // Sync inputs with default period
        const { startDate, endDate } = getPeriodDates(currentPeriod);
        const fromInput = document.getElementById('date-from');
        const toInput = document.getElementById('date-to');
        if (fromInput && fromInput._flatpickr) fromInput._flatpickr.setDate(startDate, false);
        if (toInput && toInput._flatpickr) toInput._flatpickr.setDate(endDate, true);

        loadTransactions();
    });

    // Auto-refresh disabled per user request
    // setInterval(loadTransactions, REFRESH_INTERVAL);
});

async function loadMetadata() {
    try {
        const res = await fetch('/api/metadata');
        if (res.ok) {
            const data = await res.json();
            availableMonths = data.available_months || [];
        }
    } catch (e) {
        console.error("Metadata load error", e);
    }
}

function initDatePicker() {
    const config = {
        dateFormat: "Y-m-d",
        altInput: true,
        altFormat: "F j, Y",
        altInputClass: "date-input",
        onValueUpdate: function (selectedDates, dateStr, instance) {
            if (selectedDates.length > 0 && instance.altInput) {
                const date = selectedDates[0];
                const now = new Date();
                if (date.toDateString() === now.toDateString()) {
                    instance.altInput.value = "Today";
                }
            }
        },
        disable: [
            function (date) {
                // If we have metadata, disable months not in the list
                if (!availableMonths.length) return false;

                const m = date.getMonth() + 1;
                const y = date.getFullYear();
                const key = `${y}-${m.toString().padStart(2, '0')}`;

                // Return TRUE to disable (if month is NOT in availableMonths)
                return !availableMonths.includes(key);
            }
        ]
    };

    // Check if flatpickr loaded
    if (typeof flatpickr !== 'undefined') {
        flatpickr("#date-from", config);
        flatpickr("#date-to", config);
    }
}

function setupEventListeners() {
    // Period selection
    document.querySelectorAll('.period-btn:not(#apply-custom-date)').forEach(btn => {
        btn.addEventListener('click', () => {
            const period = btn.dataset.period;

            // Handle Custom Button (just highlight)
            if (period === 'custom') {
                document.querySelectorAll('.period-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                return;
            }

            // Standard Presets
            if (period) {
                document.querySelectorAll('.period-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');

                currentPeriod = period;

                // Update Date Inputs to match preset
                let { startDate, endDate } = getPeriodDates(period);

                // Intelligent Clamp: If calculated startDate is not available, move forward
                // Only if availableMonths is populated
                if (availableMonths.length > 0) {
                    let safety = 0;
                    while (startDate < endDate && safety < 24) { // Max check 24 months
                        const m = startDate.getMonth() + 1;
                        const y = startDate.getFullYear();
                        const key = `${y}-${m.toString().padStart(2, '0')}`;

                        if (availableMonths.includes(key)) break;

                        // Move to next month
                        startDate = new Date(startDate.getFullYear(), startDate.getMonth() + 1, 1);
                        safety++;
                    }
                }

                const fromInput = document.getElementById('date-from');
                const toInput = document.getElementById('date-to');

                if (fromInput && fromInput._flatpickr) {
                    fromInput._flatpickr.setDate(startDate, false);
                }
                if (toInput && toInput._flatpickr) {
                    // Pass true to trigger value update (for 'Today' label)
                    toInput._flatpickr.setDate(endDate, true);
                }

                loadTransactions();
            }
        });
    });

    // Apply Custom Date
    const applyBtn = document.getElementById('apply-custom-date');
    if (applyBtn) {
        applyBtn.addEventListener('click', () => {
            const startVal = document.getElementById('date-from').value;
            const endVal = document.getElementById('date-to').value;

            if (startVal && endVal) {
                customStartDate = new Date(startVal + 'T00:00:00');
                customEndDate = new Date(endVal + 'T23:59:59');
                currentPeriod = 'custom';
                loadTransactions();
            } else {
                showToast('Please select both start and end dates', 'error');
            }
        });
    }

    // Sync Button
    const syncBtn = document.getElementById('sync-btn');
    if (syncBtn) syncBtn.addEventListener('click', handleSync);

    // Sortable columns
    document.querySelectorAll('.sortable').forEach(th => {
        th.addEventListener('click', () => {
            const field = th.dataset.sort;
            sortTransactions(field);
        });
    });
}

// Helper: Get bank info (logo & name)
function getBankInfo(bankCode) {
    if (!bankCode) return { logo: '', name: 'Unknown' };
    const code = bankCode.toUpperCase();

    if (BANK_ASSETS[code]) return BANK_ASSETS[code];

    // Fallback
    return {
        logo: `https://ui-avatars.com/api/?name=${code}&background=random&color=fff&size=64`,
        name: bankCode
    };
}

// Stats Calculation (Client-Side)
function recalculateStats() {
    const stats = filteredTransactions.reduce((acc, t) => {
        acc.total_transactions++;
        const amount = parseFloat(t.amount);

        // Always include in Net (transfers cancel out)
        acc.net += amount;

        // Check for exclusion (transfers/payments)
        const desc = t.description.toLowerCase();
        const cat = (t.category || '').toLowerCase();

        const isExcluded =
            cat === 'payment' ||
            cat === 'transfer' ||
            cat === 'credit card payment' ||
            desc.includes('payment to') ||
            desc.includes('payment from') ||
            desc.includes('transfer to') ||
            desc.includes('transfer from') ||
            desc.includes('credit card payment') ||
            desc.includes('online payment') ||
            desc.includes('autopay');

        if (!isExcluded) {
            if (amount > 0) acc.total_income += amount;
            else acc.total_spent += Math.abs(amount);
        }

        return acc;
    }, { total_transactions: 0, total_income: 0, total_spent: 0, net: 0 });

    updateStats(stats);
}



function setupCustomSelect(wrapperId, triggerId) {
    const wrapper = document.getElementById(wrapperId);
    const trigger = document.getElementById(triggerId);

    if (!wrapper || !trigger) return;

    // Remove old listeners? No easy way, but we check initialized flag
    // Adding fresh logic here

    trigger.onclick = (e) => {
        // Close others
        document.querySelectorAll('.custom-select').forEach(s => {
            if (s.id !== wrapperId) s.classList.remove('open');
        });
        wrapper.classList.toggle('open');
        e.stopPropagation();
    };

    // Click outside is global, added only once ideally but ok here for now
    document.addEventListener('click', (e) => {
        if (!wrapper.contains(e.target)) {
            wrapper.classList.remove('open');
        }
    });
}

async function handleSync() {
    const btn = document.getElementById('sync-btn');
    btn.disabled = true;
    btn.textContent = '⏳ Syncing...';

    try {
        const response = await fetch(`${API_BASE}/api/sync`, { method: 'POST' });
        const result = await response.json();

        if (!response.ok) throw new Error(result.detail || 'Sync failed');

        console.log('Sync result:', result);
        await loadTransactions();
        showToast(`✅ Sync complete! Added: ${result.added}, Updated: ${result.updated}`, 'success');
    } catch (error) {
        console.error('Sync error:', error);
        showToast(`❌ Sync failed: ${error.message}`, 'error');
    } finally {
        btn.disabled = false;
        btn.textContent = '☁️ Sync';
    }
}

function getPeriodDates(period) {
    const now = new Date();
    // End date is always end of today (unless custom)
    let endDate = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 23, 59, 59);
    let startDate;
    let label = '';

    if (period === 'current') {
        startDate = new Date(now.getFullYear(), now.getMonth(), 1);
        label = startDate.toLocaleString('en-US', { month: 'long', year: 'numeric' });
    } else if (period === 'last_month') {
        // Full Previous Month
        startDate = new Date(now.getFullYear(), now.getMonth() - 1, 1);
        endDate = new Date(now.getFullYear(), now.getMonth(), 0, 23, 59, 59); // Last day of prev month
        label = startDate.toLocaleString('en-US', { month: 'long', year: 'numeric' });
    } else if (period === 'ytd') {
        startDate = new Date(now.getFullYear(), 0, 1);
        label = `YTD ${now.getFullYear()}`;
    } else if (period === 'custom') {
        if (!customStartDate || !customEndDate) {
            // Fallback (should not happen if check logic is correct)
            startDate = new Date(now.getFullYear(), now.getMonth(), 1);
        } else {
            startDate = customStartDate;
            endDate = customEndDate;
            label = `${startDate.toLocaleDateString()} - ${endDate.toLocaleDateString()}`;
        }
    }

    return { startDate, endDate, label };
}

async function loadTransactions() {
    try {
        const { startDate, endDate, label } = getPeriodDates(currentPeriod);

        document.getElementById('current-month').textContent = label;

        const params = new URLSearchParams({
            start_date: startDate.toISOString(),
            end_date: endDate.toISOString()
        });

        // Load transactions
        const transResponse = await fetch(`${API_BASE}/api/transactions?${params}`);
        if (!transResponse.ok) throw new Error('Failed to fetch transactions');
        allTransactions = await transResponse.json();

        // Load stats from API
        const statsResponse = await fetch(`${API_BASE}/api/stats?${params}`);
        if (statsResponse.ok) {
            const stats = await statsResponse.json();
            updateStats(stats);
        }

        // Update UI
        // Update UI
        // Populate filter dropdowns using fixed logic (V2)
        populateFilterDropdownsFixed();
        applyFilterBar();
        updateLastUpdateTime();

    } catch (error) {
        console.error('Error loading transactions:', error);
        showError('Failed to load transactions. Please try again.');
    }
}

function updateStats(stats) {
    document.getElementById('total-count').textContent = stats.total_transactions;
    document.getElementById('total-spent').textContent = formatCurrency(stats.total_spent);
    document.getElementById('total-income').textContent = formatCurrency(stats.total_income);

    const netElement = document.getElementById('net-amount');
    netElement.textContent = formatCurrency(stats.net); // Positive = Income > Spent
    netElement.className = 'stat-value ' + (stats.net >= 0 ? 'income' : 'expenses');
}

// --- Filter State ---
let currentTypeFilter = 'all'; // 'all', 'income', 'expense'

function isExcluded(t) {
    // Check if user manually excluded
    if (t.is_excluded === 1 || t.is_excluded === true) return true;

    // Check if category-based exclusion
    const excludedCategories = ['Payment', 'Transfer', 'Credit Card Payment'];
    return excludedCategories.includes(t.category);
}

function setTypeFilter(type) {
    if (currentTypeFilter === type) {
        currentTypeFilter = 'all'; // Toggle off
    } else {
        currentTypeFilter = type;
    }

    // Update UI Cards
    document.querySelectorAll('.stat-card').forEach(c => {
        c.classList.remove('active-filter', 'active-income', 'active-expense');
    });

    if (currentTypeFilter === 'income') {
        const card = document.getElementById('total-income').closest('.stat-card');
        card.classList.add('active-filter', 'active-income');
    } else if (currentTypeFilter === 'expense') {
        const card = document.getElementById('total-spent').closest('.stat-card');
        card.classList.add('active-filter', 'active-expense');
    }

    applyFilterBar();
}

// Add Click Listeners for Stats
document.addEventListener('DOMContentLoaded', () => {
    // ... existing ...
    document.getElementById('total-income').closest('.stat-card').onclick = () => setTypeFilter('income');
    document.getElementById('total-spent').closest('.stat-card').onclick = () => setTypeFilter('expense');
    document.getElementById('total-income').closest('.stat-card').style.cursor = 'pointer';
    document.getElementById('total-spent').closest('.stat-card').style.cursor = 'pointer';
});





function sortTransactions(field, skipToggle = false) {
    if (!skipToggle) {
        if (currentSort.field === field) {
            currentSort.ascending = !currentSort.ascending;
        } else {
            currentSort.field = field;
            currentSort.ascending = false;
        }
    }

    filteredTransactions.sort((a, b) => {
        let aVal, bVal;

        switch (field) {
            case 'date':
                aVal = new Date(a.date);
                bVal = new Date(b.date);
                break;
            case 'amount':
                aVal = a.amount;
                bVal = b.amount;
                break;
            case 'description':
                aVal = a.description.toLowerCase();
                bVal = b.description.toLowerCase();
                break;
            case 'bank':
                aVal = a.bank;
                bVal = b.bank;
                break;
            case 'account':
                aVal = a.account_mask || '';
                bVal = b.account_mask || '';
                break;
            default:
                return 0;
        }

        if (aVal < bVal) return currentSort.ascending ? -1 : 1;
        if (aVal > bVal) return currentSort.ascending ? 1 : -1;
        return 0;
    });

    renderTransactions();
}

function renderTransactions() {
    const tbody = document.getElementById('transactions-body');

    if (filteredTransactions.length === 0) {
        tbody.innerHTML = `
            <tr>
                <td colspan="6" class="empty-state">
                    <div class="empty-state-icon">📭</div>
                    <div>No transactions found using current filters</div>
                </td>
            </tr>
        `;
        return;
    }

    tbody.innerHTML = filteredTransactions.map(t => {
        const date = new Date(t.date);
        const formattedDate = date.toLocaleDateString('en-US', {
            month: '2-digit',
            day: '2-digit',
            year: '2-digit'
        });

        const isExpense = t.amount < 0;
        const amountClass = isExpense ? 'expense' : 'income';
        const formattedAmount = formatCurrency(Math.abs(t.amount));
        const amountDisplay = isExpense ? `-${formattedAmount}` : `+${formattedAmount}`;

        // Detection for internal transfers (to dim them)
        // Use the same logic as stats exclusion
        const isTransfer = isExcluded(t);

        const rowClass = isTransfer ? 'transfer-row' : '';
        const descClass = isTransfer ? 'transfer-desc' : '';

        const bankInfo = getBankInfo(t.bank);
        const bankBadge = `
            <div class="bank-logo-cell" title="${bankInfo.name}">
                <img src="${bankInfo.logo}" alt="${t.bank}" onerror="this.src='https://ui-avatars.com/api/?name=${t.bank}'">
            </div>
        `;

        const isPending = t.is_pending === 'true' || t.is_pending === true;
        const pendingBadge = isPending ? '<span class="pending-badge">PENDING</span>' : '';

        const last4 = t.account_mask || '****';
        const accountDisplay = t.account_name
            ? `${t.account_name} *${last4}`
            : `*${last4}`;

        const categoryDisplay = t.category
            ? `<span class="category-badge category-cell" data-id="${t.id}" data-category="${t.category || ''}">${truncate(t.category, 20)}</span>`
            : `<span class="category-cell" data-id="${t.id}" data-category="">-</span>`;

        const excludedTitle = isTransfer ? 'title="Excluded from calculations"' : '';

        return `
            <tr class="${isPending ? 'pending-row' : ''} ${rowClass}" data-transaction-id="${t.id}" ${excludedTitle}>
                <td>${formattedDate}</td>
                <td>${bankBadge}</td>
                <td>${accountDisplay}</td>
                <td class="desc-cell ${descClass}" data-id="${t.id}">
                    ${escapeHtml(t.description)}
                    ${pendingBadge}
                    ${isTransfer ? '<span class="transfer-icon" title="Internal Transfer (Excluded from Stats)">💸</span>' : ''}
                </td>
                <td class="amount-cell ${amountClass}">${amountDisplay}</td>
                <td>${categoryDisplay}</td>
            </tr>
        `;
    }).join('');

    // Add click handlers for description (modal) and category (dropdown)
    setupTransactionClickHandlers();
}

function formatCurrency(amount) {
    return new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: 'USD'
    }).format(amount);
}

function truncate(str, maxLength) {
    if (str.length <= maxLength) return str;
    return str.substring(0, maxLength - 3) + '...';
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function updateLastUpdateTime() {
    const now = new Date();
    const timeString = now.toLocaleTimeString('en-US', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit'
    });
    document.getElementById('last-update').textContent = timeString;
}

function showError(message) {
    const tbody = document.getElementById('transactions-body');
    tbody.innerHTML = `
        <tr>
            <td colspan="6" class="empty-state">
                <div class="empty-state-icon">⚠️</div>
                <div>${escapeHtml(message)}</div>
            </td>
        </tr>
    `;
}

function showToast(message, type = 'success') {
    document.querySelectorAll('.toast').forEach(t => t.remove());

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.innerHTML = message;

    document.body.appendChild(toast);
    setTimeout(() => toast.classList.add('show'), 10);
    setTimeout(() => {
        toast.classList.remove('show');
        setTimeout(() => toast.remove(), 300);
    }, 4000);
}

// ============ CATEGORY EDITING & TRANSACTION MODAL ============

let categoriesCache = [];
let currentEditingTransactionId = null;

async function loadCategories() {
    try {
        const res = await fetch('/api/categories');
        if (res.ok) {
            const data = await res.json();
            categoriesCache = data.categories || [];
        }
    } catch (e) {
        console.error('Failed to load categories:', e);
    }
}

function setupTransactionClickHandlers() {
    // Description cell click -> open modal
    document.querySelectorAll('.desc-cell').forEach(el => {
        el.addEventListener('click', (e) => {
            const transactionId = parseInt(el.dataset.id);
            openTransactionModal(transactionId);
        });
    });

    // Category click -> open dropdown
    document.querySelectorAll('.category-cell').forEach(el => {
        el.addEventListener('click', (e) => {
            e.stopPropagation();
            const transactionId = parseInt(el.dataset.id);
            const currentCategory = el.dataset.category || '';
            openCategoryDropdown(transactionId, currentCategory, e.target);
        });
    });
}

async function openTransactionModal(transactionId) {
    try {
        const res = await fetch(`/api/transactions/${transactionId}/details`);
        if (!res.ok) throw new Error('Failed to fetch details');

        const data = await res.json();
        const t = data.transaction;
        const similar = data.similar || [];

        // Build category options for inline dropdown
        if (categoriesCache.length === 0) await loadCategories();
        const categoryOptions = categoriesCache.map(cat =>
            `<option value="${cat}" ${cat === t.category ? 'selected' : ''}>${cat}</option>`
        ).join('');

        // Populate modal details with inline category dropdown and rule row
        const detailsHtml = `
            <div class="detail-row"><span class="detail-label">Date</span><span class="detail-value">${new Date(t.date).toLocaleDateString()}</span></div>
            <div class="detail-row"><span class="detail-label">Description</span><span class="detail-value">${t.description}</span></div>
            <div class="detail-row"><span class="detail-label">Amount</span><span class="detail-value">${formatCurrency(t.amount)}</span></div>
            <div class="detail-row"><span class="detail-label">Category</span><span class="detail-value"><select id="modalCategorySelect" data-transaction-id="${t.id}" data-original="${t.category || ''}">${categoryOptions}</select></span></div>
            <div id="categoryRuleRowInline" class="category-rule-row hidden">
                <label><input type="checkbox" id="modalCreateRuleCheckbox"> Apply to future transactions</label>
                <button id="modalSaveCategoryBtn" class="btn-small">Save</button>
            </div>
            <div class="detail-row"><span class="detail-label">Bank</span><span class="detail-value">${t.bank}</span></div>
            <div class="detail-row"><span class="detail-label">Account</span><span class="detail-value">${t.account_name || 'N/A'} (*${t.account_mask || '****'})</span></div>
            <div class="detail-row"><span class="detail-label">Account Type</span><span class="detail-value">${t.account_type || 'Unknown'}</span></div>
            <div class="detail-row"><span class="detail-label">Status</span><span class="detail-value">${t.is_pending === 'true' ? 'Pending' : 'Posted'}</span></div>
        `;
        document.getElementById('modalDetails').innerHTML = detailsHtml;

        // Set up category change handler - show rule row when category changes
        const modalCatSelect = document.getElementById('modalCategorySelect');
        const categoryRuleRow = document.getElementById('categoryRuleRowInline');
        categoryRuleRow.classList.add('hidden');
        document.getElementById('modalCreateRuleCheckbox').checked = false;

        modalCatSelect.addEventListener('change', () => {
            const changed = modalCatSelect.value !== modalCatSelect.dataset.original;
            if (changed) {
                categoryRuleRow.classList.remove('hidden');
            } else {
                categoryRuleRow.classList.add('hidden');
            }
        });

        // Set up Save button handler (must be done after element is created)
        document.getElementById('modalSaveCategoryBtn').addEventListener('click', async () => {
            const select = document.getElementById('modalCategorySelect');
            const txId = parseInt(select.dataset.transactionId);
            const category = select.value;
            const createRule = document.getElementById('modalCreateRuleCheckbox').checked;

            try {
                const res = await fetch(`/api/transactions/${txId}/category`, {
                    method: 'PUT',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ category, create_rule: createRule })
                });

                if (!res.ok) throw new Error('Failed to update');

                const data = await res.json();
                showToast(`Category updated${data.rule_created ? ' (rule created)' : ''}`, 'success');

                // Hide rule row and update original value
                document.getElementById('categoryRuleRowInline').classList.add('hidden');
                select.dataset.original = category;
                document.getElementById('modalCreateRuleCheckbox').checked = false;

                // Refresh transactions list
                loadTransactions();
            } catch (e) {
                console.error('Error saving category:', e);
                showToast('Failed to update category', 'error');
            }
        });

        // Check if transaction is auto-excluded by category
        const excludedCategories = ['Payment', 'Transfer', 'Credit Card Payment'];
        const isAutoExcluded = excludedCategories.includes(t.category);

        // Set up exclude toggle
        const excludeToggle = document.getElementById('excludeToggle');
        excludeToggle.checked = t.is_excluded || isAutoExcluded;
        excludeToggle.onchange = () => toggleExclusion(transactionId, excludeToggle.checked);

        // Populate similar transactions (clickable)
        if (similar.length > 0) {
            const similarHtml = similar.map(s => `
                <div class="similar-item clickable" data-id="${s.id}">
                    <span class="similar-desc">${s.description}</span>
                    <span class="similar-meta">
                        <span>${new Date(s.date).toLocaleDateString()}</span>
                        <span>${formatCurrency(s.amount)}</span>
                    </span>
                </div>
            `).join('');
            document.getElementById('similarTransactions').innerHTML = similarHtml;

            // Add click handlers for similar transactions
            document.querySelectorAll('.similar-item.clickable').forEach(el => {
                el.addEventListener('click', () => {
                    const similarId = parseInt(el.dataset.id);
                    openTransactionModal(similarId); // Will automatically replace modal content
                });
            });
        } else {
            document.getElementById('similarTransactions').innerHTML = '<div style="color: var(--text-secondary);">No similar transactions found</div>';
        }

        // Show modal
        document.getElementById('transactionModal').classList.add('active');

    } catch (e) {
        console.error('Error opening modal:', e);
        showToast('Failed to load transaction details', 'error');
    }
}

function closeTransactionModal() {
    document.getElementById('transactionModal').classList.remove('active');
}

async function toggleExclusion(transactionId, excluded) {
    try {
        const res = await fetch(`/api/transactions/${transactionId}/exclude`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ excluded })
        });
        if (!res.ok) throw new Error('Failed to update');
        showToast(excluded ? 'Transaction excluded' : 'Transaction included', 'success');
        loadTransactions(); // Refresh to update stats
    } catch (e) {
        console.error('Error toggling exclusion:', e);
        showToast('Failed to update exclusion status', 'error');
    }
}

function openCategoryDropdown(transactionId, currentCategory, targetElement) {
    const dropdown = document.getElementById('categoryDropdown');
    const select = document.getElementById('categorySelect');

    // Ensure categories are loaded
    if (categoriesCache.length === 0) {
        loadCategories().then(() => populateDropdown());
    } else {
        populateDropdown();
    }

    function populateDropdown() {
        select.innerHTML = categoriesCache.map(cat =>
            `<option value="${cat}" ${cat === currentCategory ? 'selected' : ''}>${cat}</option>`
        ).join('');

        // Position dropdown near the clicked element
        const rect = targetElement.getBoundingClientRect();
        dropdown.style.top = `${rect.bottom + 5}px`;
        dropdown.style.left = `${rect.left}px`;

        currentEditingTransactionId = transactionId;
        dropdown.classList.remove('hidden');
    }
}

function closeCategoryDropdown() {
    document.getElementById('categoryDropdown').classList.add('hidden');
    currentEditingTransactionId = null;
}

async function saveCategory() {
    if (!currentEditingTransactionId) return;

    const category = document.getElementById('categorySelect').value;
    const createRule = document.getElementById('createRuleCheckbox').checked;

    try {
        const res = await fetch(`/api/transactions/${currentEditingTransactionId}/category`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ category, create_rule: createRule })
        });

        if (!res.ok) throw new Error('Failed to update');

        const data = await res.json();
        showToast(`Category updated${data.rule_created ? ' (rule created for future)' : ''}`, 'success');

        closeCategoryDropdown();
        loadTransactions(); // Refresh

    } catch (e) {
        console.error('Error saving category:', e);
        showToast('Failed to update category', 'error');
    }
}

// Initialize category dropdown event listeners
document.addEventListener('DOMContentLoaded', () => {
    loadCategories();

    // Modal close handlers
    document.getElementById('modalClose')?.addEventListener('click', closeTransactionModal);
    document.getElementById('transactionModal')?.addEventListener('click', (e) => {
        if (e.target.id === 'transactionModal') closeTransactionModal();
    });

    // ESC key to close modal
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            const modal = document.getElementById('transactionModal');
            if (modal && modal.classList.contains('active')) {
                closeTransactionModal();
            }
        }
    });

    // Category save button (inline dropdown)
    document.getElementById('saveCategoryBtn')?.addEventListener('click', saveCategory);

    // Note: modalSaveCategoryBtn handler is now in openTransactionModal() since it's created dynamically

    // Close dropdown when clicking outside
    document.addEventListener('click', (e) => {
        const dropdown = document.getElementById('categoryDropdown');
        if (dropdown && !dropdown.contains(e.target) && !e.target.classList.contains('category-cell')) {
            closeCategoryDropdown();
        }
    });

    // Initialize filter bar
    initFilterBarFixed();
});

// ============ FILTER BAR ============

function initFilterBar() {
    // Date picker for filter
    const filterDateInput = document.getElementById('filterDate');
    if (filterDateInput && typeof flatpickr !== 'undefined') {
        flatpickr(filterDateInput, {
            dateFormat: 'Y-m-d',
            allowInput: true,
            onChange: (dates, dateStr) => {
                filterBarState.date = dateStr;
                applyFilterBar();
            }
        });
    }

    // Custom Bank Filter (init logic)
    const bankDropdown = document.getElementById('filterBankDropdown');
    const bankOptions = document.getElementById('filterBankOptions');
    if (bankDropdown && bankOptions) {
        // Toggle dropdown
        bankDropdown.addEventListener('click', (e) => {
            bankOptions.classList.toggle('hidden');
            e.stopPropagation();
        });

        // Select option logic (delegation)
        bankOptions.addEventListener('click', (e) => {
            const option = e.target.closest('.dropdown-option');
            if (option) {
                const val = option.dataset.value;
                filterBarState.bank = val;

                // Update UI text
                const selectedSpan = document.querySelector('#filterBankSelected span');
                if (selectedSpan) {
                    if (val) {
                        selectedSpan.innerHTML = option.innerHTML;
                    } else {
                        selectedSpan.textContent = "All Banks";
                    }
                }
                document.getElementById('filterBank').value = val;

                // Hide options
                bankOptions.classList.add('hidden');

                // Trigger cascading updates
                populateFilterDropdowns(); // Update available accounts
                applyFilterBar();
                e.stopPropagation();
            }
        });
    }

    // Account filter
    document.getElementById('filterAccount')?.addEventListener('change', (e) => {
        filterBarState.account = e.target.value;
        applyFilterBar();
    });

    // Description filter (with debounce)
    let descTimeout;
    document.getElementById('filterDescription')?.addEventListener('input', (e) => {
        clearTimeout(descTimeout);
        descTimeout = setTimeout(() => {
            filterBarState.description = e.target.value.toLowerCase();
            applyFilterBar();
        }, 300);
    });

    // Amount filter (with debounce)
    let amountTimeout;
    document.getElementById('filterAmount')?.addEventListener('input', (e) => {
        clearTimeout(amountTimeout);
        amountTimeout = setTimeout(() => {
            filterBarState.amount = e.target.value.trim();
            applyFilterBar();
        }, 300);
    });

    // Category filter
    document.getElementById('filterCategory')?.addEventListener('change', (e) => {
        filterBarState.category = e.target.value;
        applyFilterBar();
    });

    // Reset button
    document.getElementById('resetFiltersBtn')?.addEventListener('click', resetFilterBar);
}

function populateFilterDropdowns() {
    // Cascading filter logic (left to right)

    // 1. Bank Options (filtered by DATE only)
    let dateFiltered = allTransactions;
    if (filterBarState.date) {
        // Strict comparison (YYYY-MM-DD strings) to fix timezone issues
        dateFiltered = allTransactions.filter(t => (t.date || '').substring(0, 10) === filterBarState.date);
    }
    const banks = [...new Set(dateFiltered.map(t => t.bank))].sort();
    updateBankDropdown(banks);

    // 2. Account Options (filtered by DATE + BANK)
    let bankFiltered = dateFiltered;
    if (filterBarState.bank) {
        bankFiltered = bankFiltered.filter(t => t.bank === filterBarState.bank);
    }
    const accounts = [...new Set(bankFiltered.map(t => {
        const mask = t.account_mask || '****';
        const name = t.account_name || '';
        return name ? `${name} *${mask}` : `*${mask}`;
    }))].sort();
    updateDropdown('filterAccount', accounts, 'All Accounts');

    // 3. Category Options (filtered by DATE + BANK + ACCOUNT + DESCRIPTION + AMOUNT)
    let preCategoryFiltered = bankFiltered;

    if (filterBarState.account) {
        preCategoryFiltered = preCategoryFiltered.filter(t => {
            const mask = t.account_mask || '****';
            const name = t.account_name || '';
            const display = name ? `${name} *${mask}` : `*${mask}`;
            return display === filterBarState.account;
        });
    }

    if (filterBarState.description) {
        preCategoryFiltered = preCategoryFiltered.filter(t => t.description.toLowerCase().includes(filterBarState.description));
    }

    if (filterBarState.amount) {
        const amtStr = filterBarState.amount;
        let operator = '=';
        let value;
        // Simple manual parsing
        if (amtStr.startsWith('>=')) { operator = '>='; value = parseFloat(amtStr.substring(2)); }
        else if (amtStr.startsWith('<=')) { operator = '<='; value = parseFloat(amtStr.substring(2)); }
        else if (amtStr.startsWith('>')) { operator = '>'; value = parseFloat(amtStr.substring(1)); }
        else if (amtStr.startsWith('<')) { operator = '<'; value = parseFloat(amtStr.substring(1)); }
        else if (amtStr.startsWith('=')) { operator = '='; value = parseFloat(amtStr.substring(1)); }
        else { value = parseFloat(amtStr); }

        if (!isNaN(value)) {
            preCategoryFiltered = preCategoryFiltered.filter(t => {
                const amt = Math.abs(t.amount);
                switch (operator) {
                    case '>': return amt > value;
                    case '<': return amt < value;
                    case '>=': return amt >= value;
                    case '<=': return amt <= value;
                    case '=': default: return Math.abs(amt - value) < 0.01;
                }
            });
        }
    }

    const categories = [...new Set(preCategoryFiltered.map(t => t.category).filter(c => c))].sort();
    updateDropdown('filterCategory', categories, 'All Categories');
}

function updateDropdown(id, options, defaultText) {
    const select = document.getElementById(id);
    if (!select) return;
    const currentVal = select.value;
    select.innerHTML = `<option value="">${defaultText}</option>` +
        options.map(o => `<option value="${o}" ${currentVal === o ? 'selected' : ''}>${o}</option>`).join('');
}

function updateAccountFilterOptions() {
    populateFilterDropdowns();
}

function applyFilterBar() {
    let result = [...allTransactions];

    // Date filter (Strict comparison)
    if (filterBarState.date) {
        // Assume t.date is YYYY-MM-DD string. Pending tx might have this too.
        result = result.filter(t => (t.date || '').substring(0, 10) === filterBarState.date);
    }

    // Bank filter
    if (filterBarState.bank) {
        result = result.filter(t => t.bank === filterBarState.bank);
    }

    // Account filter
    if (filterBarState.account) {
        // data-value is "Bank Name|1234"
        const [fBank, fMask] = filterBarState.account.split('|');
        console.log('[DEBUG] Account filter active:', filterBarState.account, '-> Bank:', fBank, 'Mask:', fMask);
        if (fMask) {
            const beforeCount = result.length;
            result = result.filter(t => {
                const mask = t.account_mask || '****';
                const match = t.bank === fBank && mask === fMask;
                if (!match && result.length < 5) {
                    console.log('[DEBUG] No match:', t.bank, mask, 'vs', fBank, fMask);
                }
                return match;
            });
            console.log('[DEBUG] Account filter reduced', beforeCount, '->', result.length);
        }
    }

    // Description filter
    if (filterBarState.description) {
        result = result.filter(t => t.description.toLowerCase().includes(filterBarState.description));
    }

    // Amount filter
    if (filterBarState.amount) {
        const amtStr = filterBarState.amount;
        let operator = '=';
        let value;

        if (amtStr.startsWith('>=')) {
            operator = '>=';
            value = parseFloat(amtStr.substring(2));
        } else if (amtStr.startsWith('<=')) {
            operator = '<=';
            value = parseFloat(amtStr.substring(2));
        } else if (amtStr.startsWith('>')) {
            operator = '>';
            value = parseFloat(amtStr.substring(1));
        } else if (amtStr.startsWith('<')) {
            operator = '<';
            value = parseFloat(amtStr.substring(1));
        } else if (amtStr.startsWith('=')) {
            operator = '=';
            value = parseFloat(amtStr.substring(1));
        } else {
            value = parseFloat(amtStr);
        }

        if (!isNaN(value)) {
            result = result.filter(t => {
                const amt = Math.abs(t.amount);
                switch (operator) {
                    case '>': return amt > value;
                    case '<': return amt < value;
                    case '>=': return amt >= value;
                    case '<=': return amt <= value;
                    case '=': default: return Math.abs(amt - value) < 0.01;
                }
            });
        }
    }

    // Category filter
    if (filterBarState.category) {
        result = result.filter(t => t.category === filterBarState.category);
    }

    // Type filter (income/expense from stat cards)
    if (currentTypeFilter === 'income') {
        result = result.filter(t => t.amount > 0);
    } else if (currentTypeFilter === 'expense') {
        result = result.filter(t => t.amount < 0);
    }

    filteredTransactions = result;

    // Default to Date Descending if no sort active, or enforce it
    // Actually applyFilterBar calls sortTransactions, so let's update currentSort if needed
    if (!currentSort.field) {
        currentSort = { field: 'date', ascending: false };
    }
    sortTransactions(currentSort.field || 'date', true); // skipToggle to preserve default sort order

    // Explicitly re-render to ensure order
    renderTransactions();
    recalculateStats();
}

function resetFilterBar() {
    filterBarState = {
        date: '',
        bank: '',
        account: '',
        description: '',
        amount: '',
        category: ''
    };

    // Reset UI
    const filterDate = document.getElementById('filterDate');
    if (filterDate && filterDate._flatpickr) {
        filterDate._flatpickr.clear();
    }
    document.getElementById('filterBank').value = '';
    // Reset custom dropdown text
    const selectedSpan = document.querySelector('#filterBankSelected span');
    if (selectedSpan) selectedSpan.textContent = "All Banks";

    document.getElementById('filterAccount').value = '';
    document.getElementById('filterDescription').value = '';
    document.getElementById('filterAmount').value = '';
    document.getElementById('filterCategory').value = '';

    // Re-populate dropdowns and apply
    populateFilterDropdowns();
    applyFilterBar(); // Use new function
}

function updateBankDropdown(banks) {
    const optionsContainer = document.getElementById('filterBankOptions');
    if (!optionsContainer) return;

    const currentVal = filterBarState.bank;

    let html = `<div class="dropdown-option ${currentVal === '' ? 'selected' : ''}" data-value="">All Banks</div>`;

    banks.forEach(bank => {
        const info = getBankInfo(bank);
        const isSelected = currentVal === bank;
        html += `
            <div class="dropdown-option ${isSelected ? 'selected' : ''}" data-value="${bank}">
                <img src="${info.logo}" alt="${bank}" onerror="this.style.display='none'">
                ${info.name}
            </div>
        `;
    });

    optionsContainer.innerHTML = html;
}

// --- FIXED FILTER BAR LOGIC (Replaces previous implementations) ---

function initFilterBarFixed() {
    // Date picker
    const filterDateInput = document.getElementById('filterDate');
    if (filterDateInput && typeof flatpickr !== 'undefined') {
        flatpickr(filterDateInput, {
            dateFormat: 'Y-m-d', // Strict format
            allowInput: true,
            onChange: (dates, dateStr) => {
                filterBarState.date = dateStr;
                populateFilterDropdownsFixed();
                applyFilterBar();
            }
        });
    }

    // Bank Filter (Custom Select)
    if (document.getElementById('filter-bank-select')) {
        setupCustomSelect('filter-bank-select', 'filter-bank-trigger');

        const bankOptions = document.getElementById('filter-bank-options');
        if (bankOptions) {
            bankOptions.addEventListener('click', (e) => {
                const option = e.target.closest('.option');
                if (option) {
                    const val = option.dataset.value;
                    filterBarState.bank = val;

                    const triggerContent = document.getElementById('filter-bank-selected-content');
                    if (triggerContent) {
                        if (val) {
                            triggerContent.innerHTML = option.innerHTML;
                        } else {
                            triggerContent.innerHTML = '<span>🏦</span> All Banks';
                        }
                    }
                    document.getElementById('filterBank').value = val;
                    document.getElementById('filter-bank-select').classList.remove('open');

                    // Reset Account when Bank changes
                    filterBarState.account = '';
                    document.getElementById('filterAccount').value = '';
                    const accContent = document.getElementById('filter-account-selected-content');
                    if (accContent) accContent.innerHTML = '<span>💳</span> All Accounts';

                    populateFilterDropdownsFixed();
                    applyFilterBar();
                    e.stopPropagation();
                }
            });
        }
    }

    // Account Filter (Custom Select)
    if (document.getElementById('filter-account-select')) {
        setupCustomSelect('filter-account-select', 'filter-account-trigger');

        const accountOptions = document.getElementById('filter-account-options');
        if (accountOptions) {
            accountOptions.addEventListener('click', (e) => {
                const option = e.target.closest('.option');
                if (option) {
                    const val = option.dataset.value;
                    console.log('[DEBUG] Account selected, setting filterBarState.account =', val);
                    filterBarState.account = val;

                    const triggerContent = document.getElementById('filter-account-selected-content');
                    if (triggerContent) {
                        if (val) {
                            triggerContent.innerHTML = option.innerHTML;
                        } else {
                            triggerContent.innerHTML = '<span>💳</span> All Accounts';
                        }
                    }
                    document.getElementById('filterAccount').value = val;
                    document.getElementById('filter-account-select').classList.remove('open');

                    populateFilterDropdownsFixed();
                    applyFilterBar();
                    e.stopPropagation();
                }
            });
        }
    }

    // Description filter
    let descTimeout;
    document.getElementById('filterDescription')?.addEventListener('input', (e) => {
        clearTimeout(descTimeout);
        descTimeout = setTimeout(() => {
            filterBarState.description = e.target.value.toLowerCase();
            populateFilterDropdownsFixed();
            applyFilterBar();
        }, 300);
    });

    // Amount filter
    let amountTimeout;
    document.getElementById('filterAmount')?.addEventListener('input', (e) => {
        clearTimeout(amountTimeout);
        amountTimeout = setTimeout(() => {
            filterBarState.amount = e.target.value.trim();
            populateFilterDropdownsFixed();
            applyFilterBar();
        }, 300);
    });

    // Category filter
    document.getElementById('filterCategory')?.addEventListener('change', (e) => {
        filterBarState.category = e.target.value;
        applyFilterBar();
    });

    // Reset button
    document.getElementById('resetFiltersBtn')?.addEventListener('click', resetFilterBarFixed);

    // Initial population
    populateFilterDropdownsFixed();
}

function populateFilterDropdownsFixed() {
    // 1. Bank Options (filtered by DATE only)
    let dateFiltered = allTransactions;
    if (filterBarState.date) {
        dateFiltered = allTransactions.filter(t => (t.date || '').substring(0, 10) === filterBarState.date);
    }
    const banks = [...new Set(dateFiltered.map(t => t.bank))].sort();
    updateBankDropdownFixed(banks);

    // 2. Account Options (filtered by DATE + BANK)
    let bankFiltered = dateFiltered;
    if (filterBarState.bank) {
        bankFiltered = bankFiltered.filter(t => t.bank === filterBarState.bank);
    }
    const accounts = [...new Map(bankFiltered.map(t => {
        const mask = t.account_mask || '****';
        const name = t.account_name || '';
        const display = name ? `${name} *${mask}` : `*${mask}`;
        const key = `${t.bank}|${mask}`;
        return [key, { display, name, mask, bank: t.bank, key }];
    })).values()].sort((a, b) => a.display.localeCompare(b.display));

    // Check validity of current account selection
    const accountKeys = accounts.map(a => a.key);
    if (filterBarState.account && !accountKeys.includes(filterBarState.account)) {
        filterBarState.account = '';
        const accSelect = document.getElementById('filterAccount');
        if (accSelect) accSelect.value = '';
        const accContent = document.getElementById('filter-account-selected-content');
        if (accContent) accContent.innerHTML = '<span>💳</span> All Accounts';
    }

    updateAccountDropdownFixed(accounts);

    // 3. Category Options (filtered by DATE + BANK + ACCOUNT + DESCRIPTION + AMOUNT)
    let preCategoryFiltered = bankFiltered;
    if (filterBarState.account) {
        preCategoryFiltered = preCategoryFiltered.filter(t => {
            const mask = t.account_mask || '****';
            const name = t.account_name || '';
            const display = name ? `${name} *${mask}` : `*${mask}`;
            return display === filterBarState.account;
        });
    }
    if (filterBarState.description) {
        preCategoryFiltered = preCategoryFiltered.filter(t => t.description.toLowerCase().includes(filterBarState.description));
    }
    if (filterBarState.amount) {
        const amtStr = filterBarState.amount;
        let operator = '=';
        let value;
        if (amtStr.startsWith('>=')) { operator = '>='; value = parseFloat(amtStr.substring(2)); }
        else if (amtStr.startsWith('<=')) { operator = '<='; value = parseFloat(amtStr.substring(2)); }
        else if (amtStr.startsWith('>')) { operator = '>'; value = parseFloat(amtStr.substring(1)); }
        else if (amtStr.startsWith('<')) { operator = '<'; value = parseFloat(amtStr.substring(1)); }
        else if (amtStr.startsWith('=')) { operator = '='; value = parseFloat(amtStr.substring(1)); }
        else { value = parseFloat(amtStr); }

        if (!isNaN(value)) {
            preCategoryFiltered = preCategoryFiltered.filter(t => {
                const amt = Math.abs(t.amount);
                switch (operator) {
                    case '>': return amt > value;
                    case '<': return amt < value;
                    case '>=': return amt >= value;
                    case '<=': return amt <= value;
                    case '=': default: return Math.abs(amt - value) < 0.01;
                }
            });
        }
    }
    const categories = [...new Set(preCategoryFiltered.map(t => t.category).filter(c => c))].sort();

    // Check validity of current category selection
    if (filterBarState.category && !categories.includes(filterBarState.category)) {
        filterBarState.category = '';
        const catSelect = document.getElementById('filterCategory');
        if (catSelect) catSelect.value = '';
    }

    updateDropdown('filterCategory', categories, 'All Categories');
}

function updateBankDropdownFixed(banks) {
    const optionsContainer = document.getElementById('filter-bank-options');
    if (!optionsContainer) return;

    const currentVal = filterBarState.bank;

    let html = `
        <div class="option ${currentVal === '' ? 'selected' : ''}" data-value="">
             <span>🏦</span> All Banks
        </div>
    `;

    banks.forEach(bank => {
        const info = getBankInfo(bank);
        const isSelected = currentVal === bank ? 'selected' : '';
        html += `
            <div class="option ${isSelected}" data-value="${bank}">
                <img src="${info.logo}" onerror="this.src='https://ui-avatars.com/api/?name=${bank}'">
                ${info.name}
            </div>
        `;
    });

    optionsContainer.innerHTML = html;
}

function resetFilterBarFixed() {
    filterBarState = { date: '', bank: '', account: '', description: '', amount: '', category: '' };

    const filterDate = document.getElementById('filterDate');
    if (filterDate && filterDate._flatpickr) filterDate._flatpickr.clear();

    document.getElementById('filterBank').value = '';
    const triggerContent = document.getElementById('filter-bank-selected-content');
    if (triggerContent) triggerContent.innerHTML = '<span>🏦</span> All Banks';

    document.getElementById('filterAccount').value = '';
    const accContent = document.getElementById('filter-account-selected-content');
    if (accContent) accContent.innerHTML = '<span>💳</span> All Accounts';

    document.getElementById('filterDescription').value = '';
    document.getElementById('filterAmount').value = '';
    document.getElementById('filterCategory').value = '';

    populateFilterDropdownsFixed();
    applyFilterBar();
}

function updateAccountDropdownFixed(accounts) {
    const optionsContainer = document.getElementById('filter-account-options');
    if (!optionsContainer) return;

    const currentVal = filterBarState.account;

    let html = `
        <div class="option ${currentVal === '' ? 'selected' : ''}" data-value="">
             <span>💳</span> All Accounts
        </div>
    `;

    accounts.forEach(acc => {
        // acc is {display, name, mask, bank, key}
        const info = getBankInfo(acc.bank);
        const isSelected = currentVal === acc.key ? 'selected' : '';

        html += `
            <div class="option ${isSelected}" data-value="${acc.key}">
                <img src="${info.logo}" onerror="this.src='https://ui-avatars.com/api/?name=${acc.bank}'">
                ${acc.display}
            </div>
        `;
    });

    optionsContainer.innerHTML = html;
}
