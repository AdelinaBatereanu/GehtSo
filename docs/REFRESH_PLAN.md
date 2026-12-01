# GehtSo refresh plan (started 2026-12-01)

Goal: make the project good enough to show others. Not a rewrite, not perfect.
Each phase gets its own branch and is reviewed before the next one starts.

Working agreement: small, focused commits with clear messages, never one commit per phase.

To resume in a new chat: "Read docs/REFRESH_PLAN.md and continue with the next unchecked phase."

## Decisions already made

- **UI:** simpler. Compact cards with the key facts always visible, nothing to expand. Last time too much effort went into interactive UI and it was buggy.
- **WebWunder installation variants:** each product came back twice (with and without installation, otherwise identical). These are merged into one offer marked "installation optional".
- **Sharing:** the share link is the page URL with address and filters in it. Results are rebuilt from cache. No server-side snapshots. This removes the stored-XSS hole in `POST /share`.
- **Hosting:** moving from Render to Hugging Face Spaces (Docker Space, port 7860). The `/dev` view is public as a demo feature.
- **Autocomplete:** bundled PLZ→city dataset plus Photon (Komoot) for streets. Nominatim's usage policy forbids autocomplete. Nominatim stays only for validating the address on search.
- **Architecture:** light OOP only, no rewrite. Keep Flask and Bootstrap. Drop pandas and `nest_asyncio`.

## Review findings (what each phase fixes)

1. **Duplicate offers:** Ping Perfect is queried with `wantsFiber=true` and `false`, and both responses contain the fiber plans, so 9 of 24 offers per address are exact copies. WebWunder variants look like duplicates (see above). → Phase 1
2. **Stored XSS:** `/share` stores offers sent by the client, and `card.js` renders them with `innerHTML`. → Phase 2
3. **App doesn't start as documented:** `from src...` imports plus `--chdir src` in the Procfile cause `ModuleNotFoundError`. The cache path depends on the working directory, which is why there were two cache folders. → Phase 1
4. **Provider errors are swallowed:** fetchers return empty results, so retries never run and "provider down" looks like "no offers". → Phase 1
5. **No data model:** DataFrames with implicit columns; promo-price logic repeated per provider. → Phase 1
6. **Frontend bugs:** the address check doesn't stop the search, overlapping searches aren't cancelled, everything re-renders once per streamed offer, Enter doesn't submit, styling is inline in JS. → Phase 4
7. **Autocomplete:** breaks the Nominatim policy, has no timeout, no keyboard navigation, and stale responses can overwrite newer ones. → Phase 5
8. **Tests:** provider tests call the real APIs, which have been offline since July 2025. → Phase 1

## Phases

### [x] Phase 1: Backend restructure (merged in PR #1)
- `Address` and `Offer` dataclasses (`src/models.py`)
- `ProviderFetcher` base class with a fixed flow: `fetch_raw()` → `parse()` → `list[Offer]`. Retries and error wrapping are handled once in the base class; fetchers raise errors instead of returning empty results.
- `OfferCache` class: one cache folder at the project root (`cache/`), the same cache keys as before so existing files still hit, and stale cache is served if the live fetch fails
- `OfferService`: cache → providers (thread pool) → cleanup, yielding one `ProviderResult` per provider (source, time taken, attempts, error, raw vs. cleaned count). Phase 3 builds on this.
- Cleanup step (`src/offer_processing.py`): remove exact duplicates and merge installation variants. Runs on cache reads too.
- `src/config.py` holds all environment variables
- Remove pandas, `nest_asyncio` and the unused filter/sort helpers; use `logging` instead of `print`
- Fix how the app starts (run from the repo root: `flask --app src.app run`, `gunicorn src.app:app`)
- Tests: provider parsers run against saved sample responses; add service and cleanup tests
- GitHub Actions CI running pytest
- The `/offers` NDJSON format stays compatible with the current frontend

### [x] Phase 2: Sharing via URL (branch `feat/share-via-url`)
- Remove `POST /share`, `/share/<id>` and `utils/snapshot.py`
- Share buttons send the current page URL (it already contains address and filters)
- Render offer text with `textContent`, never `innerHTML`
- Done: the age filter is now also restored from the URL (it was written but never read). Local leftover folders `src/snapshots/` and `src/utils/snapshots/` are untracked and can be deleted.

### [ ] Phase 3: Developer view `/dev` (public)
- NDJSON stream gains typed events (`provider_started`, `provider_done`, `offer`), or `/dev` uses its own endpoint
- The page shows a timeline per provider: cache hit/miss/stale, live or replay, time taken, attempts, errors, offer count before and after cleanup
- Replay mode (environment flag, on by default on HF): plays cached data back with realistic per-provider delays and optional injected failures, so the streaming behavior can be seen even though the APIs are dead

### [ ] Phase 4: Simpler UI
- Compact cards with everything visible: price (first 24 months), price after 24 months, speed, contract length, connection type, data limit, TV, installation (included / optional / not included), age limit
- Lighter filters; Enter submits; cancel the previous search with `AbortController`; batch re-renders while streaming
- Move inline styles into CSS; clean up loading, empty and error states

### [ ] Phase 5: Autocomplete
- Bundled PLZ→city dataset (instant, offline)
- Photon for street suggestions, restricted to the chosen city/PLZ
- Keyboard navigation, close when clicking away, ignore out-of-order responses, request timeouts

### [ ] Phase 6: Hugging Face Spaces
- Dockerfile (port 7860), Space README front matter, API keys as Space secrets
- Cache included in the image; replay mode on

### [ ] Phase 7: Docs
- README that matches the code: setup, how to run, architecture diagram, endpoint list
- Short "design decisions" section: why streaming, caching and stale fallback, how cleanup works, replay mode

## Notes and open items
- **Phase 1 outcome:** new modules `src/config.py`, `src/models.py` (Address, Offer, Installation, promo_price), `src/cache.py` (OfferCache), `src/offer_processing.py` (cleanup), `src/offer_service.py` (OfferService, ProviderResult, Source). Removed `compare_offers.py`, `utils/cache_utils.py`, `utils/data_access_utils.py`. The cache moved to the root `cache/`, and its files were rewritten in the cleaned format (582 → 453 offers, original timestamps kept).
- `ProviderResult` (source, duration, attempts, raw vs. cleaned count, cache age, error) is what phase 3 should stream to `/dev`.
- **Expired cache:** the service tries the live API first and only falls back to stale cache after the retries fail, which takes several seconds per provider while the APIs are dead. Locally, keep `CACHE_TIME` large. On HF, phase 3's replay mode should avoid the live path entirely.
- **ByteMe bug fixed along the way:** pandas parsed `installationService` as a boolean, so comparing it with `'true'` was always False. The new parser reads it correctly. Old cache data still has the old values.
- **Gunicorn:** streaming responses need `gthread` workers and a long `--timeout` (Servus Speed takes minutes live). Already set in the Procfile; reuse for the HF Dockerfile.
- **Cache gaps:** "Römerberg 23, 60311 Frankfurt am Main" has no WebWunder file. The files with hash `c6664eb706becd5593a7ad34d13410bd` belong to an address none of the README addresses match.
- Addresses are passed through `make_api_safe` (URL-encoded, e.g. `Unter+den+Linden`) before reaching the providers, so `requests` encodes them a second time. Behavior is kept as-is because cache keys depend on it and the APIs can't be tested anymore.
- Demo addresses that are in the cache: see README ("Unter den Linden 77, 10117 Berlin", etc.).
