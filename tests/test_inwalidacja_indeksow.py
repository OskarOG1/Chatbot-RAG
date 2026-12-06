import json
import os
import time

import numpy as np
import pytest

import rankings


class FaiszAtrapa:
    def __init__(self, ntotal, wyniki):
        self.ntotal = ntotal
        self.wyniki = wyniki

    def search(self, query_emb, k):
        idx = np.array([self.wyniki[:k]])
        odl = np.zeros_like(idx, dtype='float32')
        return odl, idx


class Bm25Atrapa:
    def __init__(self, corpus_size, wyniki):
        self.corpus_size = corpus_size
        self.wyniki = wyniki

    def get_scores(self, tokeny):
        return np.array(self.wyniki, dtype='float32')


def test_niezgodna_para_konczy_sie_wyjatkiem_z_obiema_liczbami(monkeypatch):
    monkeypatch.setattr(rankings, 'get_faiss', lambda agent, lang='pl': FaiszAtrapa(3, [0, 1, 2]))
    chunki = [{'tekst': f'{i}'} for i in range(4)]

    with pytest.raises(ValueError) as blad:
        rankings.ranking_faiss(np.zeros((1, 8), dtype='float32'), 'kupujacy', chunki, 'pl')

    assert '3' in str(blad.value)
    assert '4' in str(blad.value)


def test_niezgodny_bm25_konczy_sie_wyjatkiem_z_obiema_liczbami(monkeypatch):
    monkeypatch.setattr(rankings, 'get_bm25', lambda agent, lang='pl': Bm25Atrapa(3, [0.1, 0.2, 0.3]))
    chunki = [{'tekst': f'{i}'} for i in range(4)]

    with pytest.raises(ValueError) as blad:
        rankings.ranking_bm25('pytanie', 'kupujacy', 'pl', chunki)

    assert '3' in str(blad.value)
    assert '4' in str(blad.value)


def test_niezgodny_bm25_wczytuje_chunki_gdy_brak_parametru(monkeypatch):
    monkeypatch.setattr(rankings, 'get_bm25', lambda agent, lang='pl': Bm25Atrapa(2, [0.1, 0.9]))
    monkeypatch.setattr(rankings, 'wczytaj_chunki', lambda agent, lang='pl': [{'tekst': f'{i}'} for i in range(5)])

    with pytest.raises(ValueError) as blad:
        rankings.ranking_bm25('pytanie', 'kupujacy', 'pl')

    assert '2' in str(blad.value)
    assert '5' in str(blad.value)


def test_zgodny_bm25_dziala_pozycyjnie_i_z_chunkami(monkeypatch):
    monkeypatch.setattr(rankings, 'get_bm25', lambda agent, lang='pl': Bm25Atrapa(3, [0.2, 0.9, 0.5]))
    monkeypatch.setattr(rankings, 'wczytaj_chunki', lambda agent, lang='pl': [{'tekst': f'{i}'} for i in range(3)])

    assert rankings.ranking_bm25('pytanie', 'kupujacy', 'pl') == [1, 2, 0]
    assert rankings.ranking_bm25('pytanie', 'kupujacy', 'pl', [{'tekst': 'a'}] * 3) == [1, 2, 0]


def test_zgodna_para_dziala_jak_dotad(monkeypatch):
    monkeypatch.setattr(rankings, 'get_faiss', lambda agent, lang='pl': FaiszAtrapa(3, [2, 0, 1]))
    chunki = [{'tekst': f'{i}'} for i in range(3)]

    wynik = rankings.ranking_faiss(np.zeros((1, 8), dtype='float32'), 'kupujacy', chunki, 'pl')

    assert wynik == [2, 0, 1]


def test_drugie_wywolanie_bez_zmiany_pliku_nie_czyta_go_ponownie(tmp_path, monkeypatch):
    monkeypatch.setattr(rankings, 'RAG_DIR', tmp_path)
    rankings.CHUNKI_CACHE.clear()
    sciezka = tmp_path / 'chunks_kupujacy.json'
    with open(sciezka, 'w', encoding='utf-8') as plik:
        json.dump([{'tekst': 'pierwszy'}], plik)

    pierwsze = rankings.wczytaj_chunki('kupujacy', 'pl')
    drugie = rankings.wczytaj_chunki('kupujacy', 'pl')

    assert pierwsze is drugie

    rankings.CHUNKI_CACHE.clear()


def test_podmiana_pliku_uniewaznia_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(rankings, 'RAG_DIR', tmp_path)
    rankings.CHUNKI_CACHE.clear()
    sciezka = tmp_path / 'chunks_kupujacy.json'
    with open(sciezka, 'w', encoding='utf-8') as plik:
        json.dump([{'tekst': 'pierwszy'}], plik)

    rankings.wczytaj_chunki('kupujacy', 'pl')

    with open(sciezka, 'w', encoding='utf-8') as plik:
        json.dump([{'tekst': 'drugi'}], plik)
    czas = time.time()
    os.utime(sciezka, (czas + 10, czas + 10))

    wynik = rankings.wczytaj_chunki('kupujacy', 'pl')

    assert wynik == [{'tekst': 'drugi'}]

    rankings.CHUNKI_CACHE.clear()


def test_tokenizacja_usuwa_interpunkcje_i_normalizuje_trigramy():
    z_interpunkcja = rankings.tokenizacja('Płatności, zwrot? 14 dni!', 'pl')
    czyste = rankings.tokenizacja('płatności zwrot 14 dni', 'pl')
    bez_ogonkow = set(rankings.tokenizacja('platnosci', 'pl'))

    assert z_interpunkcja == czyste
    assert 'zwrot' in z_interpunkcja
    assert '14' in z_interpunkcja
    assert all('?' not in t and ',' not in t and '!' not in t for t in z_interpunkcja)
    assert all('ł' not in t and 'ś' not in t and 'ć' not in t for t in z_interpunkcja)
    assert {'#pl', 'pla', 'lat', 'nos', 'osc'}.issubset(set(z_interpunkcja) & bez_ogonkow)
