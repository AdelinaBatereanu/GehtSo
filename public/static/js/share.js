// --- Share functionality ---
// The page URL always contains the address, filters and sorting (see history.js),
// so sharing just passes on the current URL. Opening it re-runs the search.

const MESSAGE = "Look what I found! Check out these internet offers!";

function shareTarget(platform, url) {
    const encodedUrl = encodeURIComponent(url);
    const encodedMessage = encodeURIComponent(`${MESSAGE} ${url}`);
    switch (platform) {
        case 'whatsapp':
            return `https://wa.me/?text=${encodedMessage}`;
        case 'telegram':
            return `https://t.me/share/url?url=${encodedUrl}&text=${encodeURIComponent(MESSAGE)}`;
        case 'email':
            return `mailto:?subject=${encodeURIComponent('Internet offers comparison')}&body=${encodedMessage}`;
        default:
            return null;
    }
}

async function copyLink(btn, url) {
    await navigator.clipboard.writeText(url);
    const originalText = btn.textContent;
    btn.textContent = "Copied!";
    btn.classList.add('copied-feedback');
    setTimeout(() => {
        btn.textContent = originalText;
        btn.classList.remove('copied-feedback');
    }, 1200);
}

export function setupShare() {
    document.querySelectorAll('.share-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const url = window.location.href;
            const platform = btn.getAttribute('data-platform');
            if (platform === 'copy') {
                await copyLink(btn, url);
                return;
            }
            const target = shareTarget(platform, url);
            if (target) {
                window.open(target, '_blank', 'noopener,noreferrer');
            }
        });
    });
}
