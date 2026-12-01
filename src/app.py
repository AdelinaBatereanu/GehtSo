import json
import logging
from uuid import uuid4

from flask import Flask, Response, abort, jsonify, render_template, request, session, stream_with_context, url_for

from src import config
from src.cache import OfferCache
from src.models import Address
from src.offer_service import OfferService
from src.providers.registry import PROVIDERS
from src.utils import autocomplete, snapshot, validation

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = Flask(__name__)
app.secret_key = config.APP_SECRET_KEY

offer_service = OfferService(PROVIDERS, OfferCache(config.CACHE_DIR, config.CACHE_TTL_SECONDS))


@app.route("/offers")
def get_offers():
    """Stream offers for an address as NDJSON (one offer per line), provider by provider as they finish."""
    fields = {key: request.args.get(key, "").strip() for key in ("street", "house_number", "plz", "city")}
    if not all(fields.values()):
        return jsonify({"error": "All address fields (street, house_number, plz, city) are required."}), 400

    address = Address(**fields)
    if not validation.validate_address(address.street, address.house_number, address.plz, address.city):
        return jsonify({"error": "Invalid address."}), 400

    session["last_search"] = address.to_dict()

    def generate():
        for result in offer_service.search(address.sanitized()):
            for offer in result.offers:
                yield json.dumps(offer.to_dict()) + "\n"

    return Response(stream_with_context(generate()), mimetype="application/x-ndjson")


@app.route("/")
def index():
    return render_template("index.html", last_search=session.get("last_search", {}))


@app.route("/share", methods=["POST"])
def create_share():
    """Create a shareable link for offers."""
    payload = request.get_json()
    offers = payload.get("offers")
    filters = payload.get("filters", {})
    if not offers:
        return jsonify({"error": "No offers provided"}), 400
    snapshot_id = str(uuid4())
    snapshot.save_snapshot(snapshot_id, {"offers": offers, "filters": filters})
    share_url = url_for("view_share", snapshot_id=snapshot_id, _external=True)
    return jsonify({"share_url": share_url}), 201


@app.route("/share/<snapshot_id>")
def view_share(snapshot_id):
    snapshot_data = snapshot.load_snapshot(snapshot_id)
    if not snapshot_data:
        return abort(404, description="Page not found")
    return render_template("index.html", offers=snapshot_data.get("offers", []),
                           filters=snapshot_data.get("filters", {}), snapshot_id=snapshot_id, last_search={})


@app.route("/autocomplete")
def autocomplete_api():
    """Autocomplete postal codes and street names."""
    q = request.args.get("q", "").strip()
    field = request.args.get("field", "")
    if not q or field not in ("plz", "street"):
        return jsonify([]), 400
    if field == "plz":
        return jsonify(autocomplete.fetch_plz_suggestions(q))
    city = request.args.get("city", "").strip()
    if not city:
        return jsonify([]), 400
    return jsonify(autocomplete.fetch_street_suggestions(q, city))


if __name__ == "__main__":
    app.run(debug=True)
