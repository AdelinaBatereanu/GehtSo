"""
Rebuild src/data/plz_de.tsv from the GeoNames postal code dump for Germany.

    python scripts/build_plz_data.py

GeoNames data is licensed under CC BY 4.0 (https://www.geonames.org). Rows without an accuracy value
are skipped: they are company postcodes ("Großkunden-PLZ") and district names, not places people
live in.
"""
import csv
import io
import urllib.request
import zipfile
from pathlib import Path

SOURCE_URL = "https://download.geonames.org/export/zip/DE.zip"
OUTPUT = Path(__file__).resolve().parent.parent / "src" / "data" / "plz_de.tsv"


def main():
    with urllib.request.urlopen(SOURCE_URL, timeout=60) as resp:
        archive = zipfile.ZipFile(io.BytesIO(resp.read()))
    lines = archive.read("DE.txt").decode("utf-8").splitlines()

    places = {}
    for line in lines:
        fields = line.split("\t")
        plz, city, lat, lon, accuracy = fields[1], fields[2], fields[9], fields[10], fields[11]
        if accuracy:
            places[(plz, city)] = (f"{float(lat):.3f}", f"{float(lon):.3f}")

    # "Hamburg Eimsbüttel" next to "Hamburg" for the same postcode is a district: keep only the town.
    cities_by_plz = {}
    for plz, city in places:
        cities_by_plz.setdefault(plz, set()).add(city)
    rows = [
        (plz, city, *coords) for (plz, city), coords in places.items()
        if not any(city.startswith(other + " ") for other in cities_by_plz[plz])
    ]

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(["plz", "city", "lat", "lon"])
        writer.writerows(sorted(rows))
    print(f"Wrote {len(rows)} rows to {OUTPUT}")


if __name__ == "__main__":
    main()
