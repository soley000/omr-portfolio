from modedemploi.ingest import collect, xml_peek


def test_root_summary_sans_espace_de_noms(fake_zip, tmp_path):
    dest = tmp_path / "out"
    collect.extract_zip(fake_zip, dest)
    s = xml_peek.root_summary(dest / "F1234.xml")
    assert s["racine"] == "Publication"
    assert s["attributs"]["ID"] == "F1234"
    assert s["enfants"] == ["title", "Texte"]


def test_summarize_roots_et_comptage(fake_zip, tmp_path):
    dest = tmp_path / "out"
    collect.extract_zip(fake_zip, dest)
    df = xml_peek.summarize_roots(dest)
    assert len(df) == 3
    assert set(df["type"]) == {"Fiche Question-réponse", "Dossier"}
    counts = xml_peek.child_tag_counts(dest, ["F1234.xml", "N19806.xml"])
    assert counts["Texte"] == 2


def test_xml_abime_ne_plante_pas(tmp_path):
    (tmp_path / "x.xml").write_text("<a><b>non fermé", encoding="utf-8")
    s = xml_peek.root_summary(tmp_path / "x.xml")
    assert s["racine"] == "a"
