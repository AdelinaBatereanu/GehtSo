// --- Offer card ---
// Builds the card for one offer. All styling lives in styles.css (.offer-*), so the
// layout can adapt to small screens with media queries.

import { getCostPopoverContent } from './cost_popover.js';

const INSTALLATION_LABELS = { included: 'Included', optional: 'Optional', not_included: 'Not included' };

function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

/**
 * @param {Object} offer - The internet offer data.
 * @returns {HTMLElement} The card element, wrapped in a grid column.
 */
export function createCard(offer) {
    const col = el('div', 'col-12 mb-3');
    const card = el('div', 'card h-100 p-3 justify-content-between offer-card');
    const row = el('div', 'd-flex justify-content-between align-items-start flex-row offer-main');

    row.append(buildLeft(offer), buildRight(offer));
    card.appendChild(row);
    col.appendChild(card);
    return col;
}

// --- Left: logo, name, badges and "More info" ---
function buildLeft(offer) {
    const left = el('div', 'd-flex flex-row align-items-start justify-content-start offer-left');

    const img = el('img', 'rounded offer-logo');
    img.alt = `${offer.provider} logo`;
    // File names use hyphens: Vercel's CDN does not serve files with spaces in their names.
    img.src = `/static/images/${offer.provider.replaceAll(' ', '-')}.jpeg`;

    const nameContainer = el('div', 'ms-3 d-flex flex-column justify-content-start offer-name-col');
    const info = el('div', 'offer-info');
    info.appendChild(el('div', 'fs-5 product-title fw-bold mb-2', offer.name));
    if (offer.max_age) {
        info.appendChild(el('div', 'small mb-1 offer-badge', `⚠ only for people under ${offer.max_age}`));
    }
    if (offer.tv) {
        info.appendChild(el('div', 'small mb-1 offer-badge', '✓ incl. TV'));
    }
    nameContainer.appendChild(info);
    nameContainer.appendChild(buildMoreInfo(offer, nameContainer));

    left.append(img, nameContainer);
    return left;
}

function buildMoreInfo(offer, nameContainer) {
    const container = el('div', 'flex-column justify-content-start');
    const link = el('span', 'small mb-1 offer-more', 'More info');
    link.tabIndex = 0;

    let details = null;
    link.addEventListener('click', () => {
        if (details) {
            details.remove();
            details = null;
            link.textContent = 'More info';
            return;
        }
        details = buildDetails(offer);
        nameContainer.appendChild(details);
        link.textContent = 'Less info';
    });

    container.appendChild(link);
    return container;
}

// Built with textContent so offer data is never parsed as HTML
function buildDetails(offer) {
    const details = el('div', 'mt-2 small pt-2 offer-details');
    const connection = offer.connection_type?.toLowerCase() === 'dsl' ? 'DSL' : offer.connection_type;
    const rows = [
        ['Provider', offer.provider],
        ['Product', offer.name],
        ['Connection', connection],
        ['Min. contract duration', `${offer.duration_months} months`],
        ['Data limit', offer.limit_from_gb ? `${offer.limit_from_gb} GB` : 'Unlimited'],
        ['Installation', INSTALLATION_LABELS[offer.installation] ?? (offer.installation_included ? 'Included' : 'Not included')],
        ['TV', offer.tv ? offer.tv : 'Not included'],
    ];
    rows.forEach(([label, value]) => {
        const line = el('div');
        line.append(el('strong', '', `${label}: `), String(value));
        details.appendChild(line);
    });
    return details;
}

// --- Right: speed and price ---
function buildRight(offer) {
    const right = el('div', 'd-flex justify-content-end align-items-right offer-right');
    right.appendChild(el('div', 'fw-medium fs-4 offer-speed', `${offer.speed_mbps} Mbps`));

    const priceCol = el('div', 'd-flex flex-column align-items-end offer-price-col');

    // Original price and discount
    if (offer.cost_eur && offer.cost_first_years_eur && offer.cost_eur !== offer.cost_first_years_eur) {
        const original = el('div', 'd-flex align-items-right justify-content-end w-100');
        original.appendChild(el('div', 'text-muted text-decoration-line-through me-2 offer-price-old',
            `€${offer.cost_eur.toFixed(2)}`));
        const discount = ((offer.cost_eur - offer.cost_first_years_eur) / offer.cost_eur * 100).toFixed(0);
        original.appendChild(el('span', 'text-danger offer-price-old', `-${discount}%`));
        priceCol.appendChild(original);
    }

    // Monthly price in the first two years
    const price = offer.cost_first_years_eur;
    priceCol.appendChild(el('div', 'fw-bold text fs-4', `€${price ? price.toFixed(2) : 'N/A'}`));

    const label = el('div', 'small text-muted text-end offer-price-label');
    label.append(el('span', '', 'Mean cost per month'), buildPopoverTrigger(offer));
    priceCol.appendChild(label);

    priceCol.appendChild(el('div', 'offer-spacer'));
    priceCol.appendChild(el('div', 'small text-end w-100 offer-after',
        `after 24 months: €${offer.after_two_years_eur.toFixed(2)}`));

    right.appendChild(priceCol);
    return right;
}

// "?" that explains how the monthly price is calculated
function buildPopoverTrigger(offer) {
    const questionMark = el('span', 'ms-1 encircled-qm', '?');
    questionMark.tabIndex = 0;
    questionMark.setAttribute('role', 'button');
    questionMark.setAttribute('data-bs-toggle', 'popover');
    questionMark.setAttribute('data-bs-trigger', 'hover focus');
    questionMark.setAttribute('data-bs-placement', 'left');
    questionMark.setAttribute('data-bs-html', 'true');
    questionMark.setAttribute('data-bs-content', getCostPopoverContent(offer));

    setTimeout(() => {
        if (window.bootstrap && window.bootstrap.Popover) {
            new window.bootstrap.Popover(questionMark);
        }
    }, 0);
    return questionMark;
}
