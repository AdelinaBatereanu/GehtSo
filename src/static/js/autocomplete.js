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
        this.active = -1;  // index of the highlighted suggestion, -1 for none
        this.controller = null;
        this.timer = null;

        input.setAttribute('role', 'combobox');
        input.setAttribute('aria-autocomplete', 'list');
        input.setAttribute('aria-controls', list.id);
        input.setAttribute('aria-expanded', 'false');
        list.setAttribute('role', 'listbox');

        input.addEventListener('input', () => {
            clearTimeout(this.timer);
            this.timer = setTimeout(() => this.update(), DEBOUNCE_MS);
        });
        input.addEventListener('keydown', event => this.onKeydown(event));
        // Leaving the field (clicking or tabbing away) closes the list
        input.addEventListener('blur', () => this.close());
    }

    onKeydown(event) {
        if (!this.items.length) return;
        if (event.key === 'ArrowDown') {
            event.preventDefault();
            this.highlight((this.active + 1) % this.items.length);
        } else if (event.key === 'ArrowUp') {
            event.preventDefault();
            this.highlight(this.active <= 0 ? this.items.length - 1 : this.active - 1);
        } else if (event.key === 'Enter' && this.active >= 0) {
            event.preventDefault();  // pick the suggestion instead of starting the search
            this.select(this.items[this.active]);
        } else if (event.key === 'Escape') {
            event.preventDefault();
            this.close();
        }
    }

    highlight(index) {
        this.active = index;
        [...this.list.children].forEach((li, i) => {
            li.classList.toggle('active', i === index);
            li.setAttribute('aria-selected', String(i === index));
        });
        const li = this.list.children[index];
        li.scrollIntoView({ block: 'nearest' });
        this.input.setAttribute('aria-activedescendant', li.id);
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
        this.active = -1;
        this.input.removeAttribute('aria-activedescendant');
        this.input.setAttribute('aria-expanded', String(items.length > 0));
        this.list.replaceChildren(...items.map((item, i) => {
            const li = document.createElement('li');
            li.id = `${this.list.id}-${i}`;
            li.setAttribute('role', 'option');
            li.setAttribute('aria-selected', 'false');
            li.textContent = item.display;
            // Keep the focus in the field, otherwise its blur closes the list before the click lands
            li.addEventListener('mousedown', event => event.preventDefault());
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
        this.active = -1;
        this.input.removeAttribute('aria-activedescendant');
        this.input.setAttribute('aria-expanded', 'false');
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
