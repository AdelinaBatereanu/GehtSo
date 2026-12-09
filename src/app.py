import json
import logging

from flask import Flask, Response, jsonify, render_template, request, session, stream_with_context

from src import config
from src.cache import OfferCache
from src.models import Address
from src.offer_service import OfferService
from src.providers.registry import PROVIDERS
from src.providers.replay import build_replay_providers, parse_simulation
from src.utils import autocomplete, validation

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

# Static files live in public/static, where Vercel serves them from its CDN; Flask serves them locally.
app = Flask(__name__, static_folder=config.PROJECT_ROOT / "public" / "static")
app.secret_key = config.APP_SECRET_KEY

offer_service = OfferService(PROVIDERS, OfferCache(config.CACHE_DIR, config.CACHE_TTL_SECONDS),
                             mode=config.PROVIDER_MODE)
recordings = OfferCache(config.RECORDINGS_DIR, ttl_seconds=0)


def providers_for_request():
    """In replay mode, fresh simulated providers per search, optionally with simulated failures (?simulate=)."""
    if config.PROVIDER_MODE != "replay":
        return None  # the service's real providers
    behaviors = parse_simulation(request.args.get("simulate", ""), [p.name for p in PROVIDERS])
    return build_replay_providers(PROVIDERS, recordings, behaviors)


@app.route("/offers")
def get_offers():
    """
    Stream the search as NDJSON events (see OfferService.search_events), provider by provider as they finish.
    Optional: refresh=1 skips fresh cache entries; simulate=ByteMe:down,WebWunder:flaky (replay mode only).
    """
    fields = {key: request.args.get(key, "").strip() for key in ("street", "house_number", "plz", "city")}
    if not all(fields.values()):
        return jsonify({"error": "All address fields (street, house_number, plz, city) are required."}), 400

    address = Address(**fields)
    if not validation.validate_address(address.street, address.house_number, address.plz, address.city):
        return jsonify({"error": "Invalid address."}), 400

    session["last_search"] = address.to_dict()
    providers = providers_for_request()
    force_refresh = request.args.get("refresh") == "1"

    def generate():
        for event in offer_service.search_events(address.sanitized(), providers, force_refresh):
            yield json.dumps(event) + "\n"

    return Response(stream_with_context(generate()), mimetype="application/x-ndjson")


@app.route("/")
def index():
    return render_template("index.html", last_search=session.get("last_search", {}),
                           demo_addresses=config.DEMO_ADDRESSES)


@app.route("/dev")
def dev():
    """"How it works": run a search and watch what happens per provider."""
    return render_template("dev.html", mode=config.PROVIDER_MODE, demo_addresses=config.DEMO_ADDRESSES,
                           providers=[p.name for p in PROVIDERS], cache_ttl_seconds=config.CACHE_TTL_SECONDS)


@app.route("/dev/cache/clear", methods=["POST"])
def dev_clear_cache():
    """Empty the runtime cache. Only in replay mode, where it is a temporary copy, never the recordings."""
    if config.PROVIDER_MODE != "replay":
        return jsonify({"error": "Only available in replay mode."}), 403
    return jsonify({"removed": offer_service.cache.clear()})


@app.route("/autocomplete")
def autocomplete_api():
    """Autocomplete postal codes and street names."""
    q = request.args.get("q", "").strip()
    field = request.args.get("field", "")
    if not q or field not in ("plz", "street"):
        return jsonify([]), 400
    if field == "plz":
        return jsonify(autocomplete.suggest_postcodes(q))
    plz = request.args.get("plz", "").strip()
    city = request.args.get("city", "").strip()
    if not plz and not city:
        return jsonify([]), 400
    return jsonify(autocomplete.fetch_street_suggestions(q, plz, city))


if __name__ == "__main__":
    app.run(debug=True)
