"""Provider parsers run against sample responses (the real APIs have been offline since July 2025)."""
import pytest

from src.models import Address, Installation
from src.providers.fetch_byteme import ByteMeFetcher
from src.providers.fetch_pingperfect import PingPerfectFetcher, sign_payload
from src.providers.fetch_servusspeed import ServusSpeedFetcher
from src.providers.fetch_verbyndich import VerbynDichFetcher, parse_description
from src.providers.fetch_webwunder import WebWunderFetcher, build_envelope

BYTEME_CSV = """productId,providerName,speed,monthlyCostInCent,afterTwoYearsMonthlyCost,durationInMonths,connectionType,installationService,tv,limitFrom,maxAge,voucherType,voucherValue
1,Byte Basic 50,50,3000,3500,24,DSL,true,,,,absolute,4800
1,Byte Basic 50,50,3000,3500,24,DSL,true,,,,absolute,4800
2,Byte Ultra 90,90,4631,4631,12,Fiber,false,ByteLive,300,27,percentage,10
"""


def test_byteme_parse():
    offers = ByteMeFetcher().parse(BYTEME_CSV)
    assert len(offers) == 3  # duplicates are kept here and removed by the shared cleanup step
    basic, _, ultra = offers
    assert basic.installation == Installation.INCLUDED
    assert basic.voucher_fixed_eur == 48.0
    assert basic.promo_price_eur == pytest.approx(30 - 48 / 24)
    assert basic.tv is None and basic.limit_from_gb is None and basic.max_age is None
    assert ultra.connection_type == "fiber"
    assert ultra.voucher_percent == 10
    assert ultra.promo_price_eur == pytest.approx(46.31 * 0.9)
    assert (ultra.limit_from_gb, ultra.max_age) == (300, 27)


PINGPERFECT_ITEM = {
    "providerName": "Ping Premium 125",
    "productInfo": {"speed": 125, "contractDurationInMonths": 24, "connectionType": "FIBER",
                    "tv": "Pong TV", "limitFrom": None, "maxAge": None},
    "pricingDetails": {"monthlyCostInCent": 4131, "installationService": "no"},
}


def test_pingperfect_parse():
    [offer] = PingPerfectFetcher().parse([PINGPERFECT_ITEM])
    assert offer.cost_eur == 41.31
    assert offer.connection_type == "fiber"
    assert offer.installation == Installation.NOT_INCLUDED
    assert offer.limit_from_gb is None and offer.max_age is None


def test_pingperfect_signature_is_hmac_sha256_of_timestamp_and_body():
    import hashlib
    import hmac
    expected = hmac.new(b"secret", b'1700000000:{"a":1}', hashlib.sha256).hexdigest()
    assert sign_payload('{"a":1}', 1700000000, "secret") == expected


SERVUS_ITEM = {
    "servusSpeedProduct": {
        "providerName": "Servus Basic 50",
        "productInfo": {"speed": 50, "contractDurationInMonths": 12, "connectionType": "DSL",
                        "tv": "ServusTV", "limitFrom": 100, "maxAge": 31},
        "pricingDetails": {"monthlyCostInCent": 1740, "installationService": False},
        "discount": 3727,
    }
}


def test_servusspeed_parse():
    [offer] = ServusSpeedFetcher().parse([SERVUS_ITEM])
    assert offer.voucher_fixed_eur == 37.27
    assert offer.promo_price_eur == pytest.approx(17.40 - 37.27 / 24)
    assert (offer.limit_from_gb, offer.max_age) == (100, 31)


VERBYNDICH_DESCRIPTION = (
    "Für nur 31€ im Monat erhalten Sie eine DSL-Verbindung mit einer Geschwindigkeit von 25 Mbit/s. "
    "Mit diesem Angebot erhalten Sie einen Rabatt von 10% auf Ihre monatliche Rechnung bis zum 24. Monat. "
    "Der maximale Rabatt beträgt 107€. Bitte beachten Sie, dass die Mindestvertragslaufzeit 12 Monate beträgt. "
    "Ab 250GB pro Monat wird die Geschwindigkeit gedrosselt. "
    "Ab dem 25. Monat beträgt der monatliche Preis 33€."
)


def test_verbyndich_parse_description():
    data = parse_description(VERBYNDICH_DESCRIPTION)
    assert data["cost_eur"] == 31.0
    assert data["connection_type"] == "dsl"
    assert data["speed_mbps"] == 25
    assert data["duration_months"] == 12
    assert data["limit_from_gb"] == 250
    assert data["after_two_years_eur"] == 33.0
    # 10% of 31€ over 24 months = 74.40€, below the 107€ cap -> percentage applies
    assert data["promo_price_eur"] == pytest.approx(27.9)
    assert data["tv"] is None and data["max_age"] is None


def test_verbyndich_parse_skips_invalid_pages():
    pages = [
        {"product": "VerbynDich Basic 25", "description": VERBYNDICH_DESCRIPTION, "valid": True, "last": False},
        {"product": "Broken", "description": "", "valid": False, "last": True},
    ]
    offers = VerbynDichFetcher().parse(pages)
    assert [o.name for o in offers] == ["VerbynDich Basic 25"]


WEBWUNDER_XML = """<?xml version="1.0"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"
                  xmlns:ns2="http://webwunder.gendev7.check24.fun/offerservice"
                  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <soapenv:Body>
    <Output>
      <ns2:products>
        <ns2:productId>410</ns2:productId>
        <ns2:providerName>WebWunder Premium 80</ns2:providerName>
        <ns2:productInfo>
          <ns2:speed>80</ns2:speed>
          <ns2:monthlyCostInCent>4531</ns2:monthlyCostInCent>
          <ns2:monthlyCostInCentFrom25thMonth>4631</ns2:monthlyCostInCentFrom25thMonth>
          <ns2:voucher xsi:type="ns2:percentageVoucher">
            <ns2:percentage>10</ns2:percentage>
            <ns2:maxDiscountInCent>10744</ns2:maxDiscountInCent>
          </ns2:voucher>
          <ns2:contractDurationInMonths>24</ns2:contractDurationInMonths>
          <ns2:connectionType>FIBER</ns2:connectionType>
        </ns2:productInfo>
      </ns2:products>
    </Output>
  </soapenv:Body>
</soapenv:Envelope>"""


def test_webwunder_parse_applies_voucher_cap():
    [offer] = WebWunderFetcher().parse([(True, WEBWUNDER_XML)])
    assert offer.installation == Installation.INCLUDED
    assert offer.after_two_years_eur == 46.31
    # 10% of 45.31€ over 24 months = 108.74€, above the 107.44€ cap -> cap spread over 24 months
    assert offer.promo_price_eur == pytest.approx(45.31 - 107.44 / 24)


def test_webwunder_envelope_escapes_address():
    envelope = build_envelope(Address("A<b>", "1", "10115", "Berlin"), True, "dsl")
    assert "A&lt;b&gt;" in envelope and "<gs:connectionEnum>DSL</gs:connectionEnum>" in envelope


def test_byteme_request_and_response_summary():
    [request] = ByteMeFetcher().describe_requests(Address("Hauptstrasse", "5A", "10115", "Berlin"))
    public = request.to_public()
    assert public["method"] == "GET"
    assert "houseNumber=5A" in public["url"] and public["headers"] == {"X-Api-Key": "•••"}
    assert ByteMeFetcher().describe_response(BYTEME_CSV) == "CSV with 3 rows"


def test_pingperfect_requests_are_signed_and_masked():
    requests = PingPerfectFetcher().describe_requests(Address("Hauptstrasse", "5A", "10115", "Berlin"))
    assert [r.method for r in requests] == ["POST", "POST"]
    assert ['"wantsFiber":true' in r.body for r in requests] == [True, False]
    public = requests[0].to_public()
    assert public["headers"]["X-Signature"] == "•••" and public["headers"]["X-Timestamp"].isdigit()


def test_servusspeed_requests_use_basic_auth_and_describe_the_detail_step():
    ids_request, details_request = ServusSpeedFetcher().describe_requests(Address("Hauptstrasse", "5A", "10115", "Berlin"))
    assert ids_request.url.endswith("/available-products")
    assert ids_request.headers["Authorization"].startswith("Basic ")
    assert ids_request.to_public()["headers"]["Authorization"] == "•••"
    assert details_request.url.endswith("/product-details/{productId}") and details_request.note
    assert '"strasse": "Hauptstrasse"' in ids_request.body


def test_verbyndich_request_masks_api_key_in_url():
    [request] = VerbynDichFetcher().describe_requests(Address("Hauptstrasse", "5A", "10115", "Berlin"))
    assert request.body == "Hauptstrasse;5A;Berlin;10115"
    assert request.to_public()["url"].endswith("?apiKey=•••&page=0")
    assert request.allow_redirects is False


def test_webwunder_sends_one_soap_request_per_connection_type_and_installation():
    requests = WebWunderFetcher().describe_requests(Address("Hauptstrasse", "5A", "10115", "Berlin"))
    assert len(requests) == 6
    assert sum("<gs:installation>true</gs:installation>" in r.body for r in requests) == 3
    assert {r.body.split("<gs:connectionEnum>")[1][:5] for r in requests} == {"FIBER", "DSL</", "CABLE"}


def test_address_is_encoded_exactly_once_in_requests():
    address = Address("Unter den Linden", "77", "10117", "Berlin").sanitized()
    [byteme] = ByteMeFetcher().describe_requests(address)
    assert "street=Unter+den+Linden" in byteme.to_public()["url"]  # encoded once, by requests
    ping = PingPerfectFetcher().describe_requests(address)[0]
    assert '"street":"Unter den Linden"' in ping.body
    assert "<gs:street>Unter den Linden</gs:street>" in WebWunderFetcher().describe_requests(address)[0].body
