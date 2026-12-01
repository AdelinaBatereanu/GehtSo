const SECTIONS = ['slogan-placeholder', 'loading-placeholder', 'main-content', 'offline-notice'];

// Show exactly one of the page sections below the address form
function showOnly(id) {
    SECTIONS.forEach(section => {
        document.getElementById(section)?.classList.toggle('d-none', section !== id);
    });
}

export function showSlogan() { showOnly('slogan-placeholder'); }
export function showLoading() { showOnly('loading-placeholder'); }
export function showMainContent() { showOnly('main-content'); }
export function showOfflineNotice() { showOnly('offline-notice'); }
