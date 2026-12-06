import json
from pathlib import Path
import numpy as np
import faiss
from sentence_transformers import CrossEncoder
import unicodedata
import pickle
import os
import re
import sys
import simplemma
import aliasy
import strony
from lang_config import LANG

RERANKER_NAME = 'cross-encoder/mmarco-mMiniLMv2-L12-H384-v1'
RERANKER = None
RERANKER_BATCH = int(os.getenv('RERANKER_BATCH', '16'))
RERANKER_MAX_LEN = int(os.getenv('RERANKER_MAX_LEN', '128'))
RERANKER_INT8 = os.getenv('RERANKER_INT8', 'true').lower() in ('1', 'true', 'yes')

ROOT = Path(__file__).resolve().parent.parent
RAG_DIR = ROOT / 'RAG'
K_RRF = 60
TOKENY_BM25 = re.compile(r'[^\W_]+', re.UNICODE)
DOSZYCIE_SASIADOW_ON = os.getenv('DOSZYCIE_SASIADOW_ON', 'false').lower() in ('1', 'true', 'yes')
K_SASIEDZI_SEKCJI = int(os.getenv('K_SASIEDZI_SEKCJI', '5'))

def skwantyzuj(model):
    import torch
    silniki = torch.backends.quantized.supported_engines
    silnik = 'onednn' if 'onednn' in silniki else ('fbgemm' if 'fbgemm' in silniki else None)
    if silnik is None:
        print('UWAGA: brak silnika kwantyzacji, reranker zostaje w float32',
              file=sys.stderr, flush=True)
        return model
    torch.backends.quantized.engine = silnik
    torch.ao.quantization.quantize_dynamic(
        model.model, {torch.nn.Linear}, dtype=torch.qint8, inplace=True)
    return model


def get_reranker():
    global RERANKER
    if RERANKER is None:
        model = CrossEncoder(RERANKER_NAME, max_length=RERANKER_MAX_LEN)
        RERANKER = skwantyzuj(model) if RERANKER_INT8 else model
    return RERANKER

def kandydaci_rrf(query, query_emb, agent, k_surowe, lang='pl'):

    chunki = wczytaj_chunki(agent, lang)
    r_faiss = ranking_faiss(query_emb, agent, chunki, lang)
    r_bm25 = ranking_bm25(query, agent, lang, chunki)
    punkty = rrf([r_faiss, r_bm25])
    posortowane = sorted(punkty, key=punkty.get, reverse=True)

    return [(chunki[idx], punkty[idx]) for idx in posortowane][:k_surowe]

def klucz_url(chunk):
    return chunk['url']

def klucz_tresci(chunk):
    return (strony.strona_z_agenta(chunk['agent']), chunk['tytul'], chunk['tekst'])

def dedup_najlepszy(wyniki, klucz):
    najlepsze = {}
    for wpis in wyniki:
        chunk, score = wpis[0], wpis[1]
        k = klucz(chunk)
        if k not in najlepsze or score > najlepsze[k][1]:
            najlepsze[k] = wpis

    return list(najlepsze.values())

CHUNKI_NIEDOPASOWANE = set()

def sasiedzi_artykulu(chunk, sekcja, lang='pl', limit=None):
    limit = K_SASIEDZI_SEKCJI if limit is None else limit
    chunki = wczytaj_chunki(sekcja, lang)
    blok = [(i, c) for i, c in enumerate(chunki) if c['url'] == chunk['url']]
    pozycja = next((i for i, c in blok if c is chunk), None)
    if pozycja is None:
        pozycja = next((i for i, c in blok if c['tekst'] == chunk['tekst']), None)
    if pozycja is None:
        klucz = (sekcja, chunk['url'])
        if klucz not in CHUNKI_NIEDOPASOWANE:
            CHUNKI_NIEDOPASOWANE.add(klucz)
            print(f'UWAGA: chunk {chunk["url"]!r} nie znaleziony w tablicy sekcji {sekcja!r}, '
                  'doszywanie sasiadow pominiete dla tego wpisu',
                  file=sys.stderr, flush=True)
        return [chunk]

    if len(blok) > limit:
        blok = sorted(blok, key=lambda para: (abs(para[0] - pozycja), para[0]))[:limit]
    blok = sorted(blok, key=lambda para: para[0])

    return [c for _, c in blok]

def doszyj_sasiadow(unikalne, lang='pl'):
    if not unikalne:
        return unikalne

    czolowki = {}
    for i, (chunk, score, sekcja) in enumerate(unikalne):
        strona = strony.strona_z_agenta(chunk['agent'])
        if strona not in czolowki or score > czolowki[strona][1]:
            czolowki[strona] = (i, score)
    indeksy_czolowe = {i for i, _ in czolowki.values()}

    rozszerzone = []
    for i, (chunk, score, sekcja) in enumerate(unikalne):
        if i in indeksy_czolowe:
            rozszerzone.extend((sasiad, score, sekcja)
                               for sasiad in sasiedzi_artykulu(chunk, sekcja, lang))
        else:
            rozszerzone.append((chunk, score, sekcja))

    return rozszerzone

def search_reranked_multi(query, query_emb, agenci, k=3, k_surowe=20, lang='pl'):
    linki = []
    for sekcja in agenci:
        k_surowe_sekcji = k_surowe[sekcja] if isinstance(k_surowe, dict) else k_surowe
        linki.extend((chunk, wynik, sekcja) for chunk, wynik in
                     kandydaci_rrf(query, query_emb, sekcja, k_surowe_sekcji, lang))

    if not linki:
        return []

    pary = [(query, aliasy.tekst_do_retrievalu(chunk)) for chunk, _, _ in linki]
    scores = get_reranker().predict(pary, batch_size=RERANKER_BATCH)
    ocenione = [(chunk, float(s), sekcja) for (chunk, _, sekcja), s in zip(linki, scores)]

    unikalne = dedup_najlepszy(ocenione, klucz_url)
    if DOSZYCIE_SASIADOW_ON:
        unikalne = doszyj_sasiadow(unikalne, lang)
    unikalne = dedup_najlepszy(unikalne, klucz_tresci)

    posortowane = sorted(unikalne, key=lambda p: p[1], reverse=True)[:k]
    return [(chunk, score) for chunk, score, _ in posortowane]


def stempel_pliku(sciezka) -> int | None:
    try:
        return sciezka.stat().st_mtime_ns
    except OSError:
        return None


def z_cache(cache: dict, klucz: tuple, sciezka, wczytaj):
    stempel = stempel_pliku(sciezka)
    wpis = cache.get(klucz)
    if wpis is not None and wpis[0] == stempel:
        return wpis[1]
    wartosc = wczytaj(sciezka)
    cache[klucz] = (stempel, wartosc)
    return wartosc


BM25_CACHE = {}
def get_bm25(agent:str, lang:str='pl'):
    suffix = LANG[lang]['suffix']
    sciezka = RAG_DIR / f'{agent}{suffix}.bm25'

    def wczytaj(plik):
        with open(plik, 'rb') as r:
            return pickle.load(r)

    return z_cache(BM25_CACHE, (lang, agent), sciezka, wczytaj)

FAISS_CACHE = {}
def get_faiss(agent:str, lang:str='pl'):
    suffix = LANG[lang]['suffix']
    sciezka = RAG_DIR / f'{agent}{suffix}.faiss'
    return z_cache(FAISS_CACHE, (lang, agent), sciezka,
                   lambda plik: faiss.read_index(str(plik)))

CHUNKI_CACHE = {}
def wczytaj_chunki(agent:str, lang:str='pl') -> list[dict]:
    suffix = LANG[lang]['suffix']
    nazwa = f'chunks{suffix}.json' if agent == 'all' else f'chunks_{agent}{suffix}.json'
    sciezka = RAG_DIR / nazwa

    def wczytaj(plik):
        with open(plik, 'r', encoding='utf-8') as r:
            return json.load(r)

    return z_cache(CHUNKI_CACHE, (lang, agent), sciezka, wczytaj)

def ranking_faiss(query_emb, agent:str, chunki: list[dict], lang:str='pl') -> list[int]:

  index = get_faiss(agent, lang)
  if index.ntotal != len(chunki):
      raise ValueError(
          f'niezgodnosc indeksu {agent}{LANG[lang]["suffix"]}: '
          f'index.ntotal={index.ntotal} != len(chunki)={len(chunki)}'
      )
  _, idx = index.search(query_emb, len(chunki))

  return [i for i in idx[0] if i != -1]

def ortografia(token, n=3):
    t = f'#{token}'
    return [t[i:i+n] for i in range(len(t) - n + 1)] if len(t) >= n else [t]

def tokenizacja(tekst: str, lang: str = 'pl') -> list[str]:
    wynik = []
    lemma_lang = LANG[lang]['lemma_lang']

    for slowo in TOKENY_BM25.findall(tekst.lower()):
        lemantyzacja = normalizacja(simplemma.lemmatize(slowo, lang=lemma_lang))
        wynik.append(lemantyzacja)
        wynik.extend(ortografia(lemantyzacja, 3))
    return wynik

def normalizacja(tekst:str) -> str:

    tekst = tekst.replace('ł','l').replace('Ł','L')
    tekst = unicodedata.normalize('NFKD', tekst)
    tekst = ''.join(c for c in tekst if not unicodedata.combining(c))
    return tekst.lower()

def ranking_bm25(query: str, agent: str, lang: str = 'pl', chunki: list[dict] | None = None) -> list[int]:
    bm25 = get_bm25(agent, lang)
    if chunki is None:
        chunki = wczytaj_chunki(agent, lang)
    if bm25.corpus_size != len(chunki):
        raise ValueError(
            f'niezgodnosc indeksu bm25 {agent}{LANG[lang]["suffix"]}: '
            f'bm25.corpus_size={bm25.corpus_size} != len(chunki)={len(chunki)}'
        )
    wyniki = bm25.get_scores(tokenizacja(query, lang))

    return list(np.argsort(wyniki)[::-1])

def rrf(rankingi: list[list[int]]) -> dict[int, float]:

    punkty = {}
    for ranking in rankingi:

        for pozycja, idx in enumerate(ranking):
            punkty[idx] = punkty.get(idx, 0) + 1 / (K_RRF + pozycja)
            
    return punkty
