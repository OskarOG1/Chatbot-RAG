import pipeline
import strony


def test_wygrywa_sekcja_z_wyzsza_ocena():
    wyniki = [({'agent': 'sprzedaz'}, 8.0), ({'agent': 'zakupy'}, 2.0)]
    strona_wybrana, chunki, przewaga = strony.rozstrzygnij(wyniki, 'kupujacy', 5)
    assert strona_wybrana == 'sprzedajacy'
    assert przewaga == 6.0
    assert all(chunk['agent'] == 'sprzedaz' for chunk, _ in chunki)


def test_remis_rozstrzyga_przelacznik_uzytkownika():
    wyniki = [({'agent': 'zakupy'}, 1.5), ({'agent': 'sprzedaz'}, 1.5)]
    strona_wybrana, chunki, przewaga = strony.rozstrzygnij(wyniki, 'kupujacy', 5)
    assert strona_wybrana == 'kupujacy'
    assert przewaga == 0.0


def test_brak_wynikow_drugiej_strony_daje_przewage_none():
    wyniki = [({'agent': 'zakupy'}, 3.0)]
    strona_wybrana, chunki, przewaga = strony.rozstrzygnij(wyniki, 'kupujacy', 5)
    assert strona_wybrana == 'kupujacy'
    assert przewaga is None
    assert len(chunki) == 1


def test_brak_wynikow_strony_uzytkownika_wybiera_druga():
    wyniki = [({'agent': 'sprzedaz'}, 4.0)]
    strona_wybrana, chunki, przewaga = strony.rozstrzygnij(wyniki, 'kupujacy', 5)
    assert strona_wybrana == 'sprzedajacy'
    assert przewaga is None
    assert len(chunki) == 1


def test_przycina_do_k_i_odrzuca_obca_sekcje():
    wyniki = [({'agent': 'sprzedaz'}, 9.0), ({'agent': 'zakupy'}, 8.0),
              ({'agent': 'sprzedaz'}, 7.0), ({'agent': 'sprzedaz'}, 6.0)]
    strona_wybrana, chunki, przewaga = strony.rozstrzygnij(wyniki, 'kupujacy', 2)
    assert len(chunki) == 2
    assert [ocena for _, ocena in chunki] == [9.0, 7.0]


def test_mala_przewaga_obcej_sekcji_zostawia_sekcje_uzytkownika():
    # ten sam artykul pomocy stoi w obu korpusach, wiec roznica ocen miedzy wariantami
    # jest szumem i nie moze przerzucac kupujacego na wersje dla sprzedawcy
    wyniki = [({'agent': 'sprzedaz'}, 1.3), ({'agent': 'zakupy'}, 1.0)]
    strona_wybrana, chunki, przewaga = strony.rozstrzygnij(wyniki, 'kupujacy', 5)
    assert strona_wybrana == 'kupujacy'
    assert przewaga == 0.3
    assert all(chunk['agent'] == 'zakupy' for chunk, _ in chunki)


def test_przewaga_powyzej_progu_przerzuca_na_obca_sekcje():
    wyniki = [({'agent': 'sprzedaz'}, 2.0), ({'agent': 'zakupy'}, 1.0)]
    strona_wybrana, _, przewaga = strony.rozstrzygnij(wyniki, 'kupujacy', 5)
    assert strona_wybrana == 'sprzedajacy'
    assert przewaga == 1.0


def test_przewaga_dokladnie_na_progu_zostawia_sekcje_uzytkownika():
    wyniki = [({'agent': 'sprzedaz'}, 1.5), ({'agent': 'zakupy'}, 1.0)]
    assert strony.rozstrzygnij(wyniki, 'kupujacy', 5)[0] == 'kupujacy'


def test_prog_przewagi_da_sie_nadpisac_w_wywolaniu():
    wyniki = [({'agent': 'sprzedaz'}, 1.3), ({'agent': 'zakupy'}, 1.0)]
    assert strony.rozstrzygnij(wyniki, 'kupujacy', 5, przewaga_min=0.0)[0] == 'sprzedajacy'
    assert strony.rozstrzygnij(wyniki, 'kupujacy', 5, przewaga_min=9.0)[0] == 'kupujacy'


def test_zablokowana_nie_przerzuca_mimo_duzej_przewagi_obcej_sekcji():
    wyniki = [({'agent': 'sprzedaz'}, 9.0), ({'agent': 'zakupy'}, 1.0), ({'agent': 'konto'}, 0.5)]
    strona_wybrana, chunki, przewaga = strony.rozstrzygnij(
        wyniki, 'kupujacy', 5, zablokowana=True)
    assert strona_wybrana == 'kupujacy'
    assert przewaga == 8.0
    assert [c['agent'] for c, _ in chunki] == ['zakupy', 'konto']


def test_zablokowana_nie_przerzuca_gdy_brak_wynikow_sekcji_uzytkownika():
    wyniki = [({'agent': 'sprzedaz'}, 6.0)]
    strona_wybrana, chunki, przewaga = strony.rozstrzygnij(
        wyniki, 'kupujacy', 5, zablokowana=True)
    assert strona_wybrana == 'kupujacy'
    assert chunki == []
    assert przewaga is None


def test_zablokowana_dla_sprzedajacego_filtruje_scisle_i_przycina_do_k():
    wyniki = [({'agent': 'zakupy'}, 8.0), ({'agent': 'sprzedaz'}, 4.0),
              ({'agent': 'sprzedaz'}, 3.0), ({'agent': 'sprzedaz'}, 2.0)]
    strona_wybrana, chunki, przewaga = strony.rozstrzygnij(
        wyniki, 'sprzedajacy', 2, zablokowana=True)
    assert strona_wybrana == 'sprzedajacy'
    assert przewaga == 4.0
    assert [ocena for _, ocena in chunki] == [4.0, 3.0]


def test_pipeline_auto_przerzuca_sekcje_i_uruchamia_etap_2(monkeypatch, atrapa_pipeline, chunk):
    atrapa_pipeline.ustaw_etap('kupujacy', chunki=[chunk('kupujacy', score=0.0)],
                               tekst='Odpowiedz kupujacych.', sedzia=False)
    atrapa_pipeline.ustaw_etap('sprzedajacy', chunki=[chunk('sprzedaz', score=0.0)],
                               tekst='Odpowiedz sprzedajacych.', sedzia=True)
    monkeypatch.setattr(pipeline, 'pokrycie_idf', lambda tekst, chunks, lang: 1.0)

    wynik = pipeline.run('jak wystawic fakture', strona='auto', strona_jawna=True,
                         bez_korekty=True, sedzia=True, lang='pl', warstwa_ogolna=False)

    assert wynik['agent'] == 'sprzedaz'
    assert wynik['answer'] == 'Odpowiedz sprzedajacych.'
    assert wynik['cechy']['etap'] == 2
    assert wynik['nota_sekcji'] == pipeline.LANG['pl']['nota_sekcji']['sprzedajacy']


def test_pipeline_jawne_kupujacy_nie_przerzuca_na_etapie_1_ani_2(monkeypatch, atrapa_pipeline, chunk):
    atrapa_pipeline.ustaw_etap('kupujacy', chunki=[chunk('kupujacy', score=0.0)],
                               tekst='Odpowiedz kupujacych.', sedzia=False)
    atrapa_pipeline.ustaw_etap('sprzedajacy', chunki=[chunk('sprzedaz', score=5.0)],
                               tekst='Odpowiedz sprzedajacych.', sedzia=True)
    monkeypatch.setattr(pipeline, 'pokrycie_idf', lambda tekst, chunks, lang: 1.0)

    wynik = pipeline.run('prowizja od sprzedazy', strona='kupujacy', strona_jawna=True,
                         bez_korekty=True, sedzia=True, lang='pl', warstwa_ogolna=False)

    assert wynik['powod_odmowy'] == 'sedzia'
    assert wynik['agent'] == ''
    assert wynik['cechy']['etap'] == 1
    assert wynik['cechy']['strona_wybrana'] == 'kupujacy'
    assert atrapa_pipeline.wywolania['sedzia'] == 1
    assert atrapa_pipeline.wywolania['sedzia:sprzedaz'] == 0


def test_pipeline_jawne_sprzedajacy_nie_przerzuca_na_kupujacy(monkeypatch, atrapa_pipeline, chunk):
    atrapa_pipeline.ustaw_etap('kupujacy', chunki=[chunk('kupujacy', score=5.0)],
                               tekst='Odpowiedz kupujacych.', sedzia=True)
    atrapa_pipeline.ustaw_etap('sprzedajacy', chunki=[chunk('sprzedaz', score=0.0)],
                               tekst='Odpowiedz sprzedajacych.', sedzia=False)
    monkeypatch.setattr(pipeline, 'pokrycie_idf', lambda tekst, chunks, lang: 1.0)

    wynik = pipeline.run('jak zwrocic zakup', strona='sprzedajacy', strona_jawna=True,
                         bez_korekty=True, sedzia=True, lang='pl', warstwa_ogolna=False)

    assert wynik['powod_odmowy'] == 'sedzia'
    assert wynik['agent'] == ''
    assert wynik['cechy']['etap'] == 1
    assert wynik['cechy']['strona_wybrana'] == 'sprzedajacy'
    assert atrapa_pipeline.wywolania['sedzia'] == 1
    assert atrapa_pipeline.wywolania['sedzia:kupujacy'] == 0


def test_pipeline_domyslna_strona_bez_jawnej_zachowuje_przerzut(monkeypatch, atrapa_pipeline, chunk):
    atrapa_pipeline.ustaw_etap('kupujacy', chunki=[chunk('kupujacy', score=0.0)],
                               tekst='Odpowiedz kupujacych.', sedzia=True)
    atrapa_pipeline.ustaw_etap('sprzedajacy', chunki=[chunk('sprzedaz', score=5.0)],
                               tekst='Odpowiedz sprzedajacych.', sedzia=True)
    monkeypatch.setattr(pipeline, 'pokrycie_idf', lambda tekst, chunks, lang: 1.0)

    wynik = pipeline.run('prowizja od sprzedazy', strona='kupujacy',
                         bez_korekty=True, sedzia=False, lang='pl', warstwa_ogolna=False)

    assert wynik['agent'] == 'sprzedaz'
    assert wynik['answer'] == 'Odpowiedz sprzedajacych.'
    assert wynik['nota_sekcji'] == pipeline.LANG['pl']['nota_sekcji']['sprzedajacy']
