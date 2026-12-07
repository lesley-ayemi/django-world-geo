"""Build world_geo/data/world.json from ISO 3166 (Debian iso-codes) and GeoNames.

Download the three source files into a folder, then run this script on it:

    mkdir -p /tmp/world-geo-src && cd /tmp/world-geo-src
    curl -O https://salsa.debian.org/iso-codes-team/iso-codes/-/raw/v4.20.1/data/iso_3166-1.json
    curl -O https://salsa.debian.org/iso-codes-team/iso-codes/-/raw/v4.20.1/data/iso_3166-2.json
    curl -O https://download.geonames.org/export/dump/countryInfo.txt
    cd - && python tools/build_data.py /tmp/world-geo-src world_geo/data/world.json

See NOTICE for the licences of the data.
"""

import json
import re
import sys
from pathlib import Path

from django.utils.text import slugify

ISO_CODES_VERSION = "4.20.1"


def phone_code(raw):
    """GeoNames writes '234', '+1-242' or '1-809 and 1-829'. Return '+234', '+1-242', '+1-809, +1-829'."""
    parts = [p.strip().lstrip("+") for p in re.split(r"\s+and\s+|,", raw) if p.strip()]
    return ", ".join(f"+{p}" for p in parts)


def subdivision_name(name):
    # "Wales [Cymru GB-CYM]" -> "Wales": the bracket repeats an alternative name and code.
    return re.sub(r"\s*\[[^\]]*\]$", "", name).strip()


def read_geonames(path):
    rows = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        f = line.split("\t")
        rows[f[0]] = {
            "capital": f[5],
            "area_km2": float(f[6]) if f[6] else None,
            "population": int(f[7]) if f[7] else None,
            "continent": f[8],
            "tld": f[9],
            "currency_code": f[10],
            "currency_name": f[11],
            "phone_code": phone_code(f[12]),
            "postal_code_format": f[13],
            "postal_code_regex": f[14],
            "languages": f[15],
            "neighbours": sorted(n for n in f[17].split(",") if n),
        }
    return rows


def main(src, out):
    src = Path(src)
    iso1 = json.loads((src / "iso_3166-1.json").read_text(encoding="utf-8"))["3166-1"]
    iso2 = json.loads((src / "iso_3166-2.json").read_text(encoding="utf-8"))["3166-2"]
    geo = read_geonames(src / "countryInfo.txt")

    codes = {c["alpha_2"] for c in iso1}
    countries = []
    for c in sorted(iso1, key=lambda c: c["alpha_2"]):
        extra = geo.get(c["alpha_2"], {})
        name = c.get("common_name", c["name"])
        countries.append(
            {
                "code": c["alpha_2"],
                "alpha3": c["alpha_3"],
                "numeric": c["numeric"],
                "name": name,
                "iso_name": c["name"],
                "official_name": c.get("official_name", ""),
                "slug": slugify(name),
                "flag": c.get("flag", ""),
                "capital": extra.get("capital", ""),
                "continent": extra.get("continent", ""),
                "tld": extra.get("tld", ""),
                "currency_code": extra.get("currency_code", ""),
                "currency_name": extra.get("currency_name", ""),
                "phone_code": extra.get("phone_code", ""),
                "postal_code_format": extra.get("postal_code_format", ""),
                "postal_code_regex": extra.get("postal_code_regex", ""),
                "languages": extra.get("languages", ""),
                "population": extra.get("population"),
                "area_km2": extra.get("area_km2"),
                # Keep only neighbours that are ISO countries (GeoNames also lists Kosovo, XK).
                "neighbours": [n for n in extra.get("neighbours", []) if n in codes],
            }
        )

    subdivisions = [
        {
            "code": s["code"],
            "name": subdivision_name(s["name"]),
            "type": s["type"],
            "parent": s.get("parent", ""),
        }
        for s in sorted(iso2, key=lambda s: s["code"])
    ]

    # Sanity checks: fail the build rather than ship a broken dataset.
    assert len(countries) >= 249, len(countries)
    assert len({c["slug"] for c in countries}) == len(countries), "country slugs must be unique"
    assert len({c["name"] for c in countries}) == len(countries), "country names must be unique"
    sub_codes = {s["code"] for s in subdivisions}
    assert all(s["code"][:2] in codes for s in subdivisions), "subdivision with unknown country"
    assert all(not s["parent"] or s["parent"] in sub_codes for s in subdivisions), "unknown parent"
    missing = [c["code"] for c in countries if not c["continent"]]
    assert not missing, f"no GeoNames row for {missing}"

    data = {
        "source": f"ISO 3166-1 and 3166-2 via Debian iso-codes {ISO_CODES_VERSION} (LGPL-2.1-or-later); "
        "country details via GeoNames countryInfo (CC-BY 4.0)",
        "countries": countries,
        "subdivisions": subdivisions,
    }
    Path(out).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(countries)} countries, {len(subdivisions)} subdivisions -> {out}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
