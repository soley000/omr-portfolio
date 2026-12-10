import json
import zipfile

import pytest

from modedemploi.ingest import collect


def test_detect_format_ne_se_fie_pas_a_l_extension(fake_zip):
    assert fake_zip.suffix == ".xml"
    assert collect.detect_format(fake_zip) == "zip"


def test_detect_format_xml_pdf_inconnu(tmp_path):
    (tmp_path / "a.xml").write_bytes(b"\xef\xbb\xbf  <?xml version='1.0'?><a/>")
    (tmp_path / "b.bin").write_bytes(b"%PDF-1.7 ...")
    (tmp_path / "c.txt").write_bytes(b"bonjour")
    assert collect.detect_format(tmp_path / "a.xml") == "xml"
    assert collect.detect_format(tmp_path / "b.bin") == "pdf"
    assert collect.detect_format(tmp_path / "c.txt") == "inconnu"


def test_sha256_stable(fake_zip):
    assert collect.sha256(fake_zip) == collect.sha256(fake_zip)
    assert len(collect.sha256(fake_zip)) == 64


def test_date_from_name(fake_zip):
    assert collect.date_from_name(fake_zip) == "2026-10-29"
    with pytest.raises(ValueError):
        collect.date_from_name("sans_date.zip")


def test_latest_raw_file_prend_la_date_la_plus_recente(tmp_path):
    for d in ["2026-10-29", "2026-11-02", "2026-10-30"]:
        (tmp_path / f"service-public_particuliers_{d}.zip").write_bytes(b"PK\x03\x04")
    (tmp_path / "service-public_particuliers_2026-12-01.zip.manifest.json").write_text("{}")
    got = collect.latest_raw_file(tmp_path, "service-public_particuliers_")
    assert got.name == "service-public_particuliers_2026-11-02.zip"


def test_extract_zip_et_refus_dossier_plein(fake_zip, tmp_path):
    dest = tmp_path / "out"
    assert collect.extract_zip(fake_zip, dest) == 3
    with pytest.raises(FileExistsError):
        collect.extract_zip(fake_zip, dest)


def test_extract_zip_refuse_les_chemins_dangereux(tmp_path):
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("../evil.txt", "x")
    with pytest.raises(ValueError):
        collect.extract_zip(bad, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()


def test_inventory_prefixes(fake_zip, tmp_path):
    dest = tmp_path / "out"
    collect.extract_zip(fake_zip, dest)
    inv = collect.inventory(dest)
    assert sorted(inv["prefixe"]) == ["F", "N", "R"]
    assert set(inv["extension"]) == {".xml"}


def test_write_manifest(fake_zip):
    src = {"name": "Test", "attribution": "Service-Public.gouv.fr / DILA",
           "licence": "Licence Ouverte v2.0", "download_url": "https://exemple"}
    out = collect.write_manifest(fake_zip, src, n_files=3)
    m = json.loads(out.read_text(encoding="utf-8"))
    assert m["format_reel"] == "zip"
    assert m["date_fichier"] == "2026-10-29"
    assert m["attribution"] == "Service-Public.gouv.fr / DILA"
    assert m["nb_fichiers_extraits"] == 3
