// Popup logic for Udsalgstracker.
// Keep DEFAULT_SETTINGS in sync with background/background.js.
const DEFAULT_SETTINGS = {
    backendUrl: 'http://localhost:8000',
    updateInterval: 30,
    notificationsEnabled: true,
    darkMode: false,
    mutedStores: [],
    favorites: [],           // list of productKey strings
    lastUpdateAt: null,      // ISO timestamp
    activeStore: null        // null = all
};

// -- storage helpers ---------------------------------------------------------

function loadSettings() {
    return new Promise((resolve) => {
        chrome.storage.local.get(DEFAULT_SETTINGS, resolve);
    });
}

function saveSettings(partial) {
    return new Promise((resolve) => {
        chrome.storage.local.set(partial, resolve);
    });
}

// -- misc helpers ------------------------------------------------------------

function productKey(p) {
    return `${p.store || ''}::${p.name || ''}`;
}

function isSafeHttpUrl(url) {
    if (typeof url !== 'string') return false;
    try {
        const u = new URL(url);
        return u.protocol === 'http:' || u.protocol === 'https:';
    } catch { return false; }
}

function formatPrice(price) {
    if (!price || typeof price.amount !== 'number') return '';
    const amount = price.amount.toLocaleString('da-DK', { maximumFractionDigits: 2 });
    return `${amount} ${price.currency || 'DKK'}`;
}

function discountPercent(price) {
    const orig = price && price.original_amount;
    const now = price && price.amount;
    if (typeof orig !== 'number' || typeof now !== 'number' || orig <= 0 || now >= orig) return null;
    return Math.round((1 - now / orig) * 100);
}

function formatTimestamp(iso) {
    if (!iso) return 'never';
    const d = new Date(iso);
    if (isNaN(d.getTime())) return 'never';
    return d.toLocaleString(undefined, {
        hour: '2-digit', minute: '2-digit',
        day: '2-digit', month: 'short'
    });
}

let toastTimer = null;
function showToast(msg) {
    const el = document.getElementById('toast');
    el.textContent = msg;
    el.hidden = false;
    requestAnimationFrame(() => el.classList.add('show'));
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
        el.classList.remove('show');
        setTimeout(() => { el.hidden = true; }, 250);
    }, 1800);
}

function applyTheme(isDark) {
    document.documentElement.toggleAttribute('data-theme', isDark);
    if (isDark) document.documentElement.setAttribute('data-theme', 'dark');
}

// -- data fetching -----------------------------------------------------------

async function fetchSalesData(backendUrl) {
    const url = `${backendUrl.replace(/\/+$/, '')}/scrape/all`;
    const response = await fetch(url, {
        method: 'GET',
        headers: { 'Accept': 'application/json' }
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
}

// -- rendering (XSS-safe: uses textContent / createElement) ------------------

function renderStoreFilter(allStores, settings, state) {
    const bar = document.getElementById('storeFilter');
    bar.replaceChildren();
    if (allStores.length === 0) { bar.hidden = true; return; }
    bar.hidden = false;

    const makeChip = (label, value) => {
        const chip = document.createElement('button');
        chip.className = 'chip';
        chip.type = 'button';
        chip.textContent = label;
        chip.dataset.store = value || '';
        if ((state.activeStore || null) === (value || null)) chip.classList.add('active');
        if (value && settings.mutedStores.includes(value)) chip.classList.add('muted');
        chip.addEventListener('click', () => {
            state.activeStore = value || null;
            saveSettings({ activeStore: state.activeStore });
            renderStoreFilter(allStores, settings, state);
            renderSales(state.lastData, settings, state);
        });
        chip.addEventListener('contextmenu', (e) => {
            e.preventDefault();
            if (!value) return;
            const muted = new Set(settings.mutedStores);
            if (muted.has(value)) muted.delete(value); else muted.add(value);
            settings.mutedStores = [...muted];
            saveSettings({ mutedStores: settings.mutedStores });
            renderStoreFilter(allStores, settings, state);
            showToast(muted.has(value) ? `Muted ${value}` : `Unmuted ${value}`);
        });
        chip.title = value ? 'Click to filter. Right-click to mute/unmute notifications.' : 'Show all stores';
        return chip;
    };

    bar.appendChild(makeChip('All', null));
    allStores.forEach(store => bar.appendChild(makeChip(store, store)));
}

function renderProductRow(product, settings) {
    const li = document.createElement('li');
    li.className = 'product';

    const main = document.createElement('div');
    main.className = 'product-main';

    const nameEl = document.createElement('div');
    nameEl.className = 'product-name';
    nameEl.textContent = product.name || '(unnamed)';
    main.appendChild(nameEl);

    const priceEl = document.createElement('div');
    priceEl.className = 'product-price';
    priceEl.textContent = formatPrice(product.price);

    const pct = discountPercent(product.price);
    if (pct !== null) {
        const origEl = document.createElement('span');
        origEl.className = 'original';
        origEl.textContent = formatPrice({
            amount: product.price.original_amount,
            currency: product.price.currency
        });
        priceEl.appendChild(origEl);

        const badge = document.createElement('span');
        badge.className = 'discount-badge';
        badge.textContent = `-${pct}%`;
        priceEl.appendChild(badge);
    }
    main.appendChild(priceEl);

    li.appendChild(main);

    // Favorite star
    const star = document.createElement('button');
    star.className = 'star-btn';
    star.type = 'button';
    star.setAttribute('aria-label', 'Toggle favorite');
    const key = productKey(product);
    const isFav = settings.favorites.includes(key);
    star.textContent = isFav ? '\u2605' : '\u2606';
    if (isFav) star.classList.add('active');
    star.addEventListener('click', (e) => {
        e.stopPropagation();
        const favs = new Set(settings.favorites);
        if (favs.has(key)) favs.delete(key); else favs.add(key);
        settings.favorites = [...favs];
        saveSettings({ favorites: settings.favorites });
        const nowFav = favs.has(key);
        star.textContent = nowFav ? '\u2605' : '\u2606';
        star.classList.toggle('active', nowFav);
        showToast(nowFav ? 'Added to favorites' : 'Removed from favorites');
    });
    li.appendChild(star);

    if (isSafeHttpUrl(product.url)) {
        li.addEventListener('click', () => {
            chrome.tabs.create({ url: product.url });
        });
    }

    return li;
}

function renderSales(data, settings, state) {
    const container = document.getElementById('salesContainer');
    const noSalesMsg = document.getElementById('noSalesMessage');
    container.replaceChildren();

    const products = (data && Array.isArray(data.products)) ? data.products : [];
    if (products.length === 0) {
        noSalesMsg.hidden = false;
        return;
    }

    // Filter by active store.
    let filtered = products;
    if (state.activeStore) {
        filtered = products.filter(p => (p.store || 'Unknown') === state.activeStore);
    }

    // Favorites-only toggle.
    if (state.favoritesOnly) {
        const favSet = new Set(settings.favorites);
        filtered = filtered.filter(p => favSet.has(productKey(p)));
    }

    if (filtered.length === 0) {
        noSalesMsg.hidden = false;
        return;
    }
    noSalesMsg.hidden = true;

    // Group by store.
    const byStore = new Map();
    filtered.forEach(p => {
        const store = p.store || 'Unknown';
        if (!byStore.has(store)) byStore.set(store, []);
        byStore.get(store).push(p);
    });

    // Sort products so favorites float to the top.
    const favSet = new Set(settings.favorites);
    byStore.forEach(list => {
        list.sort((a, b) => {
            const af = favSet.has(productKey(a)) ? 0 : 1;
            const bf = favSet.has(productKey(b)) ? 0 : 1;
            return af - bf;
        });
    });

    for (const [store, list] of byStore) {
        const section = document.createElement('div');
        section.className = 'sale-item';

        const nameEl = document.createElement('div');
        nameEl.className = 'store-name';
        nameEl.textContent = store;
        section.appendChild(nameEl);

        const ul = document.createElement('ul');
        ul.className = 'store-products';

        list.forEach(p => ul.appendChild(renderProductRow(p, settings)));

        section.appendChild(ul);
        container.appendChild(section);
    }
}

// -- main --------------------------------------------------------------------

async function refresh(settings, state, { manual = false } = {}) {
    const statusEl = document.getElementById('status');
    const refreshBtn = document.getElementById('refreshBtn');
    statusEl.classList.remove('error');
    statusEl.textContent = 'Updating...';
    refreshBtn.disabled = true;

    try {
        const data = await fetchSalesData(settings.backendUrl);
        state.lastData = data;

        const allStores = [...new Set((data.products || []).map(p => p.store || 'Unknown'))].sort();
        renderStoreFilter(allStores, settings, state);
        renderSales(data, settings, state);

        const now = new Date().toISOString();
        settings.lastUpdateAt = now;
        await saveSettings({ lastUpdateAt: now });
        document.getElementById('lastUpdate').textContent = `Last updated: ${formatTimestamp(now)}`;
        statusEl.textContent = `${(data.products || []).length} product(s) on sale`;
        if (manual) showToast('Updated');
    } catch (err) {
        console.error('Refresh failed:', err);
        statusEl.classList.add('error');
        statusEl.textContent = `Error: ${err.message || 'could not reach backend'}`;
        if (manual) showToast('Update failed');
    } finally {
        refreshBtn.disabled = false;
    }
}

document.addEventListener('DOMContentLoaded', async () => {
    const settings = await loadSettings();
    applyTheme(!!settings.darkMode);

    const state = {
        activeStore: settings.activeStore || null,
        favoritesOnly: false,
        lastData: null
    };

    // Show any prior timestamp immediately.
    document.getElementById('lastUpdate').textContent =
        `Last updated: ${formatTimestamp(settings.lastUpdateAt)}`;

    // Refresh button.
    document.getElementById('refreshBtn').addEventListener('click', () => {
        refresh(settings, state, { manual: true });
    });

    // Favorites toggle.
    const favBtn = document.getElementById('favoritesBtn');
    favBtn.addEventListener('click', () => {
        state.favoritesOnly = !state.favoritesOnly;
        favBtn.setAttribute('aria-pressed', String(state.favoritesOnly));
        favBtn.textContent = state.favoritesOnly ? '\u2605' : '\u2606';
        renderSales(state.lastData, settings, state);
    });

    // Settings modal.
    const modal = document.getElementById('settingsModal');
    const settingsBtn = document.getElementById('settingsBtn');
    const closeBtn = document.getElementById('closeSettings');
    const settingsForm = document.getElementById('settingsForm');

    const openModal = () => {
        document.getElementById('backendUrl').value = settings.backendUrl;
        document.getElementById('updateInterval').value = settings.updateInterval;
        document.getElementById('notificationsEnabled').checked = settings.notificationsEnabled;
        document.getElementById('darkMode').checked = !!settings.darkMode;
        modal.hidden = false;
    };
    const closeModal = () => { modal.hidden = true; };

    settingsBtn.addEventListener('click', openModal);
    closeBtn.addEventListener('click', closeModal);
    modal.addEventListener('click', (e) => { if (e.target === modal) closeModal(); });
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && !modal.hidden) closeModal();
    });

    settingsForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const newSettings = {
            backendUrl: document.getElementById('backendUrl').value.trim().replace(/\/+$/, ''),
            updateInterval: parseInt(document.getElementById('updateInterval').value, 10),
            notificationsEnabled: document.getElementById('notificationsEnabled').checked,
            darkMode: document.getElementById('darkMode').checked
        };
        Object.assign(settings, newSettings);
        await saveSettings(newSettings);
        applyTheme(newSettings.darkMode);
        closeModal();
        showToast('Settings saved');
    });

    // Kick off initial load.
    refresh(settings, state);
});
