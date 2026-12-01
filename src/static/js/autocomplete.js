// Suggestion lists under the postcode and street fields.

const DEBOUNCE_MS = 250;
const TIMEOUT_MS = 4000;

class Autocomplete {
    /**
     * @param {HTMLInputElement} input
     * @param {HTMLUListElement} list   where the suggestions are shown
     * @param {(query: string) => string|null} buildUrl  request URL, or null to show nothing
     * @param {(item: object) => void} onSelect
     */
    constructor({ input, list, buildUrl, onSelect }) {
        this.input = input;
        this.list = list;
        this.buildUrl = buildUrl;
        this.onSelect = onSelect;
        this.items = [];
        this.controller = null;
        this.timer = null;

        input.addEventListener('input', () => {
            clearTimeout(this.timer);
            this.timer = setTimeout(() => this.update(), DEBOUNCE_MS);
        });
    }

    async update() {
        // Only the newest request counts: cancel the previous one so a slow, older
        // response can never replace the suggestions for what is typed now.
        this.controller?.abort();
        const url = this.buildUrl(this.input.value.trim());
        if (!url) {
            this.close();
            return;
        }
        const controller = new AbortController();
        this.controller = controller;
        const timeout = setTimeout(() => controller.abort(), TIMEOUT_MS);
        try {
            const response = await fetch(url, { signal: controller.signal });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const items = await response.json();
            if (controller === this.controller) this.show(items);
        } catch {
            if (controller === this.controller) this.close();
        } finally {
            clearTimeout(timeout);
        }
    }

    show(items) {
        this.items = items;
        this.list.replaceChildren(...items.map(item => {
            const li = document.createElement('li');
            li.textContent = item.display;
            li.addEventListener('click', () => this.select(item));
            return li;
        }));
    }

    select(item) {
        this.close();
        this.onSelect(item);
    }

    close() {
        clearTimeout(this.timer);
        this.controller?.abort();
        this.controller = null;
        this.items = [];
        this.list.replaceChildren();
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const plzInput = document.getElementById('plz');
    const cityInput = document.getElementById('city');
    const streetInput = document.getElementById('street');

    new Autocomplete({
        input: plzInput,
        list: document.getElementById('plz-suggestions'),
        buildUrl: q => /^\d{1,5}$/.test(q)
            ? `/autocomplete?${new URLSearchParams({ field: 'plz', q })}`
            : null,
        onSelect: item => {
            plzInput.value = item.postcode;
            cityInput.value = item.city;
            streetInput.focus();
        },
    });

    new Autocomplete({
        input: streetInput,
        list: document.getElementById('street-suggestions'),
        buildUrl: q => {
            const plz = plzInput.value.trim();
            const city = cityInput.value.trim();
            return q && (plz || city)
                ? `/autocomplete?${new URLSearchParams({ field: 'street', q, plz, city })}`
                : null;
        },
        onSelect: item => {
            streetInput.value = item.display;
            document.getElementById('house_number').focus();
        },
    });
});
