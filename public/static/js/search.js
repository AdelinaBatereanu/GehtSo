import { showLoading, showSlogan, showMainContent, showOfflineNotice } from "./ui.js";
import { state, updateResults, applyFiltersAndUpdateResults } from "./main.js";

let controller = null; // AbortController of the running search

// --- Main search trigger ---
export async function triggerSearch() {
    const streetInput = document.getElementById('street');
    const houseNumberInput = document.getElementById('house_number');
    const plzInput = document.getElementById('plz');
    const cityInput = document.getElementById('city');
    const ageInput = document.getElementById('age_input');

    // Check the input before anything else; nothing is sent if it is incomplete
    const inputError = validateInput(streetInput, houseNumberInput, plzInput, cityInput, ageInput);
    if (inputError) {
        showError(inputError.message);
        inputError.field.focus();
        return;
    }
    hideError();

    // A new search replaces one that is still streaming
    controller?.abort();
    controller = new AbortController();
    const { signal } = controller;

    state.currentPage = 1;
    state.allOffers = [];
    showLoading();
    setSpinner(true);

    const params = new URLSearchParams({
        street: streetInput.value.trim(),
        house_number: houseNumberInput.value.trim(),
        plz: plzInput.value.trim(),
        city: cityInput.value.trim(),
    });

    try {
        const response = await fetch(`/offers?${params}`, { signal });
        if (!response.ok) {
            showError(await errorMessage(response));
            state.allOffers = [];
            updateResults([]);
            showSlogan();
            return;
        }

        showMainContent();
        const summary = await handleStreamingResponse(response, state.allOffers);

        // No provider had offers and at least one failed: explain and offer the demo addresses
        if (summary && summary.total_offers === 0 && summary.failed_providers.length > 0) {
            showOfflineNotice();
            return;
        }
        applyFiltersAndUpdateResults();
    } catch (err) {
        if (err.name === 'AbortError') return; // replaced by a newer search
        showError("Could not reach the server. Please try again.");
        showSlogan();
    } finally {
        if (controller?.signal === signal) setSpinner(false);
    }
}

// --- Helper functions ---

function validateInput(street, houseNumber, plz, city, age) {
    const empty = [plz, city, street, houseNumber].find(field => !field.value.trim());
    if (empty) {
        return { message: "Please fill in all address fields.", field: empty };
    }
    if (age && age.value.trim() !== "") {
        const value = Number(age.value.trim());
        if (isNaN(value) || value <= 0) {
            return { message: "Please enter a valid age", field: age };
        }
    }
    return null;
}

async function errorMessage(response) {
    try {
        const data = await response.json();
        if (data?.error === "Invalid address.") {
            return "The address could not be found. Please check your input.";
        }
        if (data?.error) return data.error;
    } catch (e) {
        // not JSON
    }
    return "An error occurred. Please try again.";
}

function showError(message) {
    const errorDiv = document.getElementById('address-error');
    errorDiv.textContent = message;
    errorDiv.classList.remove('d-none');
}

function hideError() {
    document.getElementById('address-error').classList.add('d-none');
}

function setSpinner(visible) {
    document.getElementById('loading-spinner').classList.toggle('d-none', !visible);
}

// Handle streaming response: NDJSON events, one JSON object per line.
// Only "offer" events matter for the result list; the others describe what happens
// per provider and are used by the /dev view.
async function handleStreamingResponse(response, allOffers) {
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let summary = null;

    while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split('\n');
        buffer = lines.pop(); // last line may be incomplete

        for (const line of lines) {
            if (!line.trim()) continue;
            const event = JSON.parse(line);
            if (event.type === 'offer') {
                allOffers.push(event.offer);
            } else if (event.type === 'provider_result') {
                applyFiltersAndUpdateResults(); // render once per provider, not once per offer
            } else if (event.type === 'search_done') {
                summary = event;
            }
        }
    }
    return summary;
}
