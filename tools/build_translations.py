"""Build world_geo/locale from the translations in Debian iso-codes.

Download and unpack the iso-codes source that matches world.json, then run this
script on it (it needs polib: pip install polib):

    mkdir -p /tmp/iso-codes && cd /tmp/iso-codes
    curl -L https://salsa.debian.org/iso-codes-team/iso-codes/-/archive/v4.20.1/iso-codes-v4.20.1.tar.gz | tar -xz --strip-components=1
    cd - && python tools/build_translations.py /tmp/iso-codes

Only the names world_geo displays are kept, and only for languages Django supports.
Country names use the gettext context "country" and subdivision names "subdivision",
because one English name can mean both: Georgia the country and Georgia the US state
translate differently in Russian, for example.
"""

import json
import shutil
import sys
from pathlib import Path

import polib
from django.conf import global_settings
from django.utils.translation import to_locale

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_data import ISO_CODES_VERSION, subdivision_name  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LOCALE = ROOT / "world_geo" / "locale"

# iso-codes file names that don't map onto a Django language code by themselves.
LANGUAGE_CODES = {"zh_CN": "zh-hans", "zh_TW": "zh-hant", "sr@latin": "sr-latn", "nb_NO": "nb"}


def django_code(stem):
    return LANGUAGE_CODES.get(stem, stem.replace("_", "-").lower())


def catalog(path):
    """``{msgid: msgstr}`` for the translated, non-fuzzy entries of a .po file."""
    if not path.exists():
        return {}
    return {
        e.msgid: e.msgstr
        for e in polib.pofile(str(path))
        if e.msgstr and e.msgstr != e.msgid and not e.obsolete and "fuzzy" not in e.flags
    }


def main(src):
    src = Path(src)
    data = json.loads((ROOT / "world_geo" / "data" / "world.json").read_text(encoding="utf-8"))
    iso1 = json.loads((src / "data" / "iso_3166-1.json").read_text(encoding="utf-8"))["3166-1"]
    iso2 = json.loads((src / "data" / "iso_3166-2.json").read_text(encoding="utf-8"))["3166-2"]
    django_languages = {code for code, _ in global_settings.LANGUAGES}

    # Each name we display, with the iso-codes msgid that translates it.
    countries = {}  # displayed name -> iso-codes msgid
    for c in iso1:
        countries[c.get("common_name", c["name"])] = c.get("common_name", c["name"])
    subdivisions = {}  # displayed name -> iso-codes msgid ("Wales" -> "Wales [Cymru GB-CYM]")
    for s in iso2:
        subdivisions.setdefault(subdivision_name(s["name"]), s["name"])
    assert set(countries) == {c["name"] for c in data["countries"]}, "world.json is out of step with iso-codes"

    if LOCALE.exists():
        shutil.rmtree(LOCALE)
    built = []
    for po_path in sorted((src / "iso_3166-1").glob("*.po")):
        code = django_code(po_path.stem)
        if code not in django_languages:
            continue
        names1 = catalog(po_path)
        names2 = catalog(src / "iso_3166-2" / po_path.name)

        po = polib.POFile()
        po.metadata = {
            "Project-Id-Version": f"django-world-geo (iso-codes {ISO_CODES_VERSION})",
            "Language": code,
            "MIME-Version": "1.0",
            "Content-Type": "text/plain; charset=UTF-8",
            "Content-Transfer-Encoding": "8bit",
        }
        for name, msgid in sorted(countries.items()):
            if msgid in names1:
                po.append(polib.POEntry(msgctxt="country", msgid=name, msgstr=names1[msgid]))
        for name, msgid in sorted(subdivisions.items()):
            if msgid in names2:
                po.append(polib.POEntry(msgctxt="subdivision", msgid=name, msgstr=subdivision_name(names2[msgid])))
        if not po:
            continue

        out = LOCALE / to_locale(code) / "LC_MESSAGES"
        out.mkdir(parents=True)
        po.save(str(out / "django.po"))
        po.save_as_mofile(str(out / "django.mo"))
        n_countries = sum(e.msgctxt == "country" for e in po)
        built.append((code, n_countries, len(po) - n_countries))

    for code, c, s in built:
        print(f"{code:8} {c:3} countries  {s:5} subdivisions")
    print(f"{len(built)} languages -> {LOCALE.relative_to(ROOT)}")


if __name__ == "__main__":
    main(sys.argv[1])
