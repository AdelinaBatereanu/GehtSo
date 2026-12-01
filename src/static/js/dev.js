// Developer view: runs a search against /offers and visualizes the event stream.

const SOURCE_LABELS = {
    live: 'from provider',
    cache: 'from cache',
    stale_cache: 'cache after failure',
    none: 'failed',
};
const MIN_SCALE_MS = 5000; // the timeline is at least 5 s wide and grows with slower searches

let controller = null;      // AbortController of the running search
let rows = {};              // provider name -> { bar, status, doneMs }
let startedAt = 0;
let scaleMs = MIN_SCALE_MS;
let animation = null;

const $ = id => document.getElementById(id);

function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

function setMessage(text) {
    $('dev-message').textContent = text;
}

// --- Request ---

function buildUrl() {
    const option = $('dev-address').selectedOptions[0];
    const params = new URLSearchParams({
        street: option.dataset.street,
        house_number: option.dataset.houseNumber,
        plz: option.dataset.plz,
        city: option.dataset.city,
    });
    const simulate = [...document.querySelectorAll('.dev-simulate')]
        .filter(select => select.value !== 'normal')
        .map(select => `${select.dataset.provider}:${select.value}`);
    if (simulate.length) params.set('simulate', simulate.join(','));
    if ($('dev-refresh').checked) params.set('refresh', '1');
    return `/offers?${params}`;
}

async function runSearch() {
    controller?.abort(); // a new search replaces a running one
    controller = new AbortController();
    const url = buildUrl();

    resetView();
    log(0, `GET ${url}`);
    setMessage('Searching…');

    let response;
    try {
        response = await fetch(url, { signal: controller.signal });
    } catch (err) {
        if (err.name !== 'AbortError') setMessage(`Request failed: ${err.message}`);
        return;
    }
    if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        setMessage(body.error || `Request failed with status ${response.status}`);
        return;
    }

    startedAt = performance.now();
    try {
        await readEvents(response, handleEvent);
    } catch (err) {
        if (err.name !== 'AbortError') setMessage(`Stream interrupted: ${err.message}`);
    } finally {
        stopAnimation();
    }
}

async function readEvents(response, onEvent) {
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop();
        lines.filter(line => line.trim()).forEach(line => onEvent(JSON.parse(line)));
    }
}

// --- Events ---

function handleEvent(event) {
    const now = Math.round(performance.now() - startedAt);
    switch (event.type) {
        case 'search_started':
            log(now, `search_started  mode=${event.mode}  providers=${event.providers.join(', ')}`);
            buildTimeline(event.providers);
            startAnimation();
            break;
        case 'provider_result':
            log(now, `provider_result ${JSON.stringify(withoutType(event))}`);
            finishRow(event);
            break;
        case 'offer': {
            const o = event.offer;
            log(now, `offer           ${o.provider} · ${o.name} · ${o.speed_mbps} Mbit/s · ${o.cost_first_years_eur.toFixed(2)} €`, 'dev-log-offer');
            break;
        }
        case 'search_done':
            log(now, `search_done     ${JSON.stringify(withoutType(event))}`);
            showSummary(event);
            break;
    }
}

function withoutType(event) {
    const { type, ...rest } = event;
    return rest;
}

// --- Timeline ---

function resetView() {
    stopAnimation();
    rows = {};
    scaleMs = MIN_SCALE_MS;
    $('dev-timeline').replaceChildren();
    $('dev-summary').replaceChildren();
    $('dev-log').replaceChildren();
}

function buildTimeline(providers) {
    const timeline = $('dev-timeline');
    timeline.replaceChildren();
    providers.forEach(name => {
        const row = el('div', 'dev-row');
        const label = el('div', 'dev-row-name', name);
        const track = el('div', 'dev-track');
        const bar = el('div', 'dev-bar running');
        track.appendChild(bar);
        const status = el('div', 'dev-row-status small text-secondary', 'waiting for response…');
        row.append(label, track, status);
        timeline.appendChild(row);
        rows[name] = { bar, status, doneMs: null };
    });
}

function finishRow(result) {
    const row = rows[result.provider];
    if (!row) return;
    row.doneMs = result.elapsed_ms;
    row.bar.className = `dev-bar source-${result.source}`;

    const parts = [SOURCE_LABELS[result.source] ?? result.source, `${result.duration_ms} ms`];
    if (result.attempts) parts.push(`${result.attempts} attempt${result.attempts > 1 ? 's' : ''}`);
    if (result.count || result.raw_count) {
        const cleaned = result.raw_count - result.count;
        parts.push(`${result.count} offers` + (cleaned ? ` (${cleaned} removed in cleanup)` : ''));
    }
    if (result.cache_age_seconds !== null) parts.push(`cache age ${formatAge(result.cache_age_seconds)}`);

    row.status.replaceChildren(el('span', '', parts.join(' · ')));
    row.status.className = 'dev-row-status small';
    if (result.error) {
        row.status.appendChild(el('div', 'dev-error', result.error));
    }
    render();
}

function formatAge(seconds) {
    if (seconds < 90) return `${seconds} s`;
    if (seconds < 5400) return `${Math.round(seconds / 60)} min`;
    if (seconds < 172800) return `${Math.round(seconds / 3600)} h`;
    return `${Math.round(seconds / 86400)} days`;
}

function render() {
    const elapsed = performance.now() - startedAt;
    scaleMs = Math.max(scaleMs, elapsed * 1.1);
    Object.values(rows).forEach(({ bar, doneMs }) => {
        const ms = doneMs ?? elapsed;
        bar.style.width = `${Math.max(0.5, Math.min(100, (ms / scaleMs) * 100))}%`;
    });
}

function startAnimation() {
    const tick = () => {
        render();
        animation = requestAnimationFrame(tick);
    };
    animation = requestAnimationFrame(tick);
}

function stopAnimation() {
    if (animation) cancelAnimationFrame(animation);
    animation = null;
}

function showSummary(done) {
    const failed = done.failed_providers.length
        ? ` · problems with ${done.failed_providers.join(', ')}`
        : '';
    $('dev-summary').textContent = `${done.total_offers} offers in ${done.elapsed_ms} ms${failed}`;
    setMessage('');
}

// --- Event log ---
// Every line uses the time the browser received it, so the log is always in order.
// Server-side timings are part of the event JSON (elapsed_ms, duration_ms).

function log(ms, text, className) {
    const line = el('div', className, `+${String(ms).padStart(5)} ms  ${text}`);
    const logEl = $('dev-log');
    logEl.appendChild(line);
    logEl.scrollTop = logEl.scrollHeight;
}

// --- Cache ---

async function clearCache() {
    const response = await fetch('/dev/cache/clear', { method: 'POST' });
    const body = await response.json().catch(() => ({}));
    setMessage(response.ok ? `Cache cleared (${body.removed} entries).` : (body.error || 'Could not clear the cache.'));
}

document.addEventListener('DOMContentLoaded', () => {
    $('dev-run').addEventListener('click', runSearch);
    $('dev-clear-cache')?.addEventListener('click', clearCache);
});
