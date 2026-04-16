// Background service worker for Udsalgstracker.
// Keep DEFAULT_SETTINGS in sync with popup/popup.js.

const DEFAULT_SETTINGS = {
    backendUrl: 'http://localhost:8000',
    updateInterval: 30,
    notificationsEnabled: true,
    mutedStores: []
};

const ALARM_ID = 'udsalgstracker-alarm';
const PREV_SALES_KEY = '__previousSalesStatus';

async function getSettings() {
    return new Promise((resolve) => {
        chrome.storage.local.get(DEFAULT_SETTINGS, resolve);
    });
}

async function getPreviousSales() {
    return new Promise((resolve) => {
        chrome.storage.local.get({ [PREV_SALES_KEY]: {} }, (items) => {
            resolve(items[PREV_SALES_KEY] || {});
        });
    });
}

async function setPreviousSales(status) {
    return new Promise((resolve) => {
        chrome.storage.local.set({ [PREV_SALES_KEY]: status }, resolve);
    });
}

async function checkForSales() {
    const settings = await getSettings();
    const mutedStores = new Set(settings.mutedStores || []);

    try {
        const base = settings.backendUrl.replace(/\/+$/, '');
        const response = await fetch(`${base}/check-sales`);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const data = await response.json();
        const status = data.sales_status || {};

        // Active (unmuted) stores with sales.
        const activeStores = Object.entries(status)
            .filter(([store, hasSale]) => hasSale && !mutedStores.has(store))
            .map(([store]) => store);

        // Update badge.
        if (activeStores.length > 0) {
            chrome.action.setBadgeText({ text: String(activeStores.length) });
            chrome.action.setBadgeBackgroundColor({ color: '#fe5370' });
        } else {
            chrome.action.setBadgeText({ text: '' });
        }

        // Only notify about newly-discovered sales (diff vs previous run).
        if (settings.notificationsEnabled) {
            const previous = await getPreviousSales();
            const freshlyNew = activeStores.filter(store => !previous[store]);
            if (freshlyNew.length > 0) {
                const title = freshlyNew.length === 1
                    ? `Sale on ${freshlyNew[0]}`
                    : `Sales on ${freshlyNew.length} stores`;
                const message = freshlyNew.length === 1
                    ? 'Open the extension to see products.'
                    : `New sales: ${freshlyNew.join(', ')}`;
                chrome.notifications.create(`udsalg-${Date.now()}`, {
                    type: 'basic',
                    iconUrl: 'assets/icon-128.png',
                    title,
                    message,
                    priority: 2
                });
            }
        }

        await setPreviousSales(status);
    } catch (error) {
        console.error('Error checking sales:', error);
        chrome.action.setBadgeText({ text: '!' });
        chrome.action.setBadgeBackgroundColor({ color: '#95a5a6' });
        chrome.action.setTitle({ title: `Udsalgstracker — backend unreachable (${error.message})` });
    }
}

async function setupPeriodicCheck() {
    const settings = await getSettings();
    const intervalMinutes = Math.max(1, Number(settings.updateInterval) || 30);

    await chrome.alarms.clear(ALARM_ID);
    chrome.alarms.create(ALARM_ID, { periodInMinutes: intervalMinutes });
    console.log(`Alarm set to check every ${intervalMinutes} minutes`);

    checkForSales();
}

chrome.alarms.onAlarm.addListener((alarm) => {
    if (alarm.name === ALARM_ID) checkForSales();
});

// Re-arm the alarm if any setting that affects scheduling/fetching changed.
chrome.storage.onChanged.addListener((changes, areaName) => {
    if (areaName !== 'local') return;
    if (changes.updateInterval || changes.backendUrl) {
        setupPeriodicCheck();
    } else if (changes.mutedStores || changes.notificationsEnabled) {
        // Re-evaluate badge without scheduling a new alarm.
        checkForSales();
    }
});

// Clicking a notification opens the extension popup's target page (the store list).
chrome.notifications.onClicked.addListener((notificationId) => {
    chrome.notifications.clear(notificationId);
    // MV3: opening the popup programmatically isn't always supported;
    // focusing the extension icon is the best portable behavior. A click on the
    // icon opens the popup.
    if (chrome.action.openPopup) {
        chrome.action.openPopup().catch(() => { /* best effort */ });
    }
});

chrome.runtime.onInstalled.addListener(() => {
    console.log('Udsalgstracker extension installed');
    setupPeriodicCheck();
});

chrome.runtime.onStartup.addListener(() => setupPeriodicCheck());

// Fire once when service worker wakes up.
setupPeriodicCheck();
