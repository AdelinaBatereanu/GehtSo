"""
WebWunder: SOAP API. One request per connection type and installation option (6 in total),
which are sent concurrently.
"""
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from xml.sax.saxutils import escape

from src import config
from src.models import Address, Installation, Offer, promo_price
from .base import ProviderFetcher, RequestSpec

BASE_URL = "https://webwunder.gendev7.check24.fun/endpunkte/soap/ws/getInternetOffers"
NS = {
    "soapenv": "http://schemas.xmlsoap.org/soap/envelope/",
    "ns2": "http://webwunder.gendev7.check24.fun/offerservice",
}
XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
CONNECTION_TYPES = ["fiber", "dsl", "cable"]


def build_envelope(address: Address, installation: bool, connection_type: str) -> str:
    a = {k: escape(v) for k, v in address.to_dict().items()}
    return f"""<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"
                  xmlns:gs="http://webwunder.gendev7.check24.fun/offerservice">
    <soapenv:Header/>
    <soapenv:Body>
        <gs:legacyGetInternetOffers>
            <gs:input>
                <gs:installation>{str(installation).lower()}</gs:installation>
                <gs:connectionEnum>{connection_type.upper()}</gs:connectionEnum>
                <gs:address>
                    <gs:street>{a['street']}</gs:street>
                    <gs:houseNumber>{a['house_number']}</gs:houseNumber>
                    <gs:city>{a['city']}</gs:city>
                    <gs:plz>{a['plz']}</gs:plz>
                    <gs:countryCode>DE</gs:countryCode>
                </gs:address>
            </gs:input>
        </gs:legacyGetInternetOffers>
    </soapenv:Body>
</soapenv:Envelope>"""


def parse_products(xml_text: str, installation: bool) -> list[Offer]:
    root = ET.fromstring(xml_text)
    output = root.find("soapenv:Body", NS).find("Output")
    offers = []
    for prod in output.findall("ns2:products", NS):
        info = prod.find("ns2:productInfo", NS)
        cost = int(info.find("ns2:monthlyCostInCent", NS).text) / 100
        voucher = info.find("ns2:voucher", NS)
        if voucher.attrib.get(XSI_TYPE) == "ns2:percentageVoucher":
            percent = int(voucher.find("ns2:percentage", NS).text)
            fixed = int(voucher.find("ns2:maxDiscountInCent", NS).text) / 100
        else:
            percent = None
            fixed = int(voucher.find("ns2:discountInCent", NS).text) / 100
        offers.append(Offer(
            provider="WebWunder",
            name=prod.find("ns2:providerName", NS).text,
            speed_mbps=int(info.find("ns2:speed", NS).text),
            cost_eur=cost,
            duration_months=int(info.find("ns2:contractDurationInMonths", NS).text),
            connection_type=info.find("ns2:connectionType", NS).text.lower(),
            promo_price_eur=promo_price(cost, percent=percent, fixed_eur=fixed),
            after_two_years_eur=int(info.find("ns2:monthlyCostInCentFrom25thMonth", NS).text) / 100,
            installation=Installation.INCLUDED if installation else Installation.NOT_INCLUDED,
            voucher_fixed_eur=fixed,
            voucher_percent=percent,
        ))
    return offers


class WebWunderFetcher(ProviderFetcher):
    name = "WebWunder"

    def _request(self, address: Address, installation: bool, connection_type: str) -> RequestSpec:
        return RequestSpec("POST", BASE_URL, body=build_envelope(address, installation, connection_type),
                           headers={"X-Api-Key": config.WEBWUNDER_API_KEY or ""},
                           secret_keys=("X-Api-Key",))

    def describe_requests(self, address: Address) -> list[RequestSpec]:
        return [self._request(address, installation, connection_type)
                for installation, connection_type in product([True, False], CONNECTION_TYPES)]

    def fetch_raw(self, address: Address) -> list[tuple[bool, str]]:
        combinations = list(product([True, False], CONNECTION_TYPES))

        def send(combination: tuple[bool, str]) -> tuple[bool, str]:
            installation, connection_type = combination
            return installation, self._request(address, installation, connection_type).send(timeout=10).text

        with ThreadPoolExecutor(max_workers=len(combinations)) as pool:
            return list(pool.map(send, combinations))

    def describe_response(self, raw: list[tuple[bool, str]]) -> str:
        return f"{len(raw)} SOAP responses"

    def parse(self, raw: list[tuple[bool, str]]) -> list[Offer]:
        return [offer for installation, xml_text in raw for offer in parse_products(xml_text, installation)]
