# Chatbot RAG: odpowiedzi wyłącznie z bazy dokumentów

[![CI](https://github.com/OskarOG1/Chatbot-RAG/actions/workflows/ci.yml/badge.svg)](https://github.com/OskarOG1/Chatbot-RAG/actions/workflows/ci.yml)

Chatbot, który na pytania o Allegro odpowiada **tylko na podstawie dostarczonych artykułów**, nigdy z ogólnej wiedzy modelu. Każda taka odpowiedź ma odnośniki do źródeł. Gdy odpowiedzi nie ma w bazie, system odmawia zamiast zmyślać. Pytanie spoza domeny Allegro może dostać krótką odpowiedź ogólną bez źródeł, obwarowaną własnym zestawem bramek (trzeci szczebel na diagramie niżej, domyślnie wyłączony w konfiguracji demo przez `OGOLNA_ON=false`).

**Demo: [ogflow.pl](https://ogflow.pl)**

Baza testowa: 668 artykułów Allegro Pomoc, dwie sekcje (kupujący, sprzedający) w dwóch językach. Projekt edukacyjny, niezwiązany z Allegro.

Cały łańcuch napisany bez frameworka RAG. Zależności produkcyjne to `sentence-transformers`, `faiss-cpu`, `rank-bm25`, `simplemma`, `morfeusz2`, `wordfreq`, `httpx`, `numpy`, `fastapi`, `uvicorn`. Retrieval, fuzja rankingów, bramki odmowy, orkiestracja i strumieniowanie są własne.

> Pełny zapis pracy, czyli każda decyzja z pomiarem i każda hipoteza odrzucona liczbami, jest w osobnym pliku: **[DECYZJE.md](DECYZJE.md)**. Ten README opisuje sam system i jego liczby.

---

## Liczby

| Co mierzone | Wynik |
|---|---|
| Baza wiedzy | 668 artykułów, 3828 fragmentów: PL 354 art. (2386 frag.: 888 kupujący, 1498 sprzedający), EN 314 art. (1442 frag.: 641 kupujący, 801 sprzedający) |
| Trafność wyszukiwania, top 5 (2026-08-26, zestawy ze znanym źródłem) | kupujący PL **0.700** · sprzedaż PL **0.950** · kupujący EN **0.760** · sprzedaż EN **1.000** |
| Retrieval na 172 realnych pytaniach (baza `B`, tryb `Auto` przy znanej etykiecie) | `cytat` **51/172** · `hit@3` **86/172** · `hit@8` **106/172** |
| Tryb `Auto` vs jawny wybór `Kupuję`/`Sprzedaję` (`strona_jawna`, 172 realne pytania) | `Auto`: `cytat` **54/172**, `hit@8` **109/172** · jawny wybór na właściwej zakładce: `cytat` **69/172**, `hit@8` **127/172** |
| Retrieval po aliasach (77 pytań PL ze znanym źródłem) | do generacji **76/77** · źródło wśród linków **62/77** · źródło na 1. miejscu **49/77** · trafienie sekcji **70/77** |
| Odpowiedź bez odmowy, pełny pipeline (historyczny punkt odniesienia: Bielik-11B, GOLDEN, kupujący PL, 50 pytań) | **49/50** |
| Oczekiwane źródło w odpowiedzi, pełny pipeline (historyczny punkt odniesienia: Bielik-11B, GOLDEN, kupujący PL, 50 pytań) | **40/50** |
| Odpowiedź bez odmowy, pełny pipeline (historyczny punkt odniesienia: Bielik-11B, 50 realnych pytań z forum Allegro) | **40/50** |
| Fałszywe odmowy na bramce pokrycia | PL 0/29 · EN 1/50 |
| Pytania nie na temat złapane, pełny łańcuch | PL **25/26** (próg rerankera 17, sędzia 8) |
| Testy jednostkowe | **717** testów jednostkowych, CI na każdym pushu i PR |
| Model odpowiadający | `MODEL` i `MODEL_EN` w `.env`, domyślnie apertus 8B; prefiks dostawcy przełącza wywołanie na OpenRouter |

**Skąd te liczby.** Wiersz „trafność wyszukiwania" to historyczny pomiar z 2026-08-26 na ścieżce, która obsługuje ruch: korekta literówek, embedding, BM25 i FAISS z RRF po obu sekcjach naraz, reranker, rozstrzygnięcie strony przez `strony.rozstrzygnij`. Zestawy: kupujący PL i EN po 50 pytań, sprzedaż PL 20, sprzedaż EN 19, wszystkie ze znanym źródłem (`Pomiary/dane_measure.json` oraz `RAG/golden_*.json`). Wcześniejsze wartości w tym wierszu (kupujący PL 0.840) pochodziły z innej konfiguracji: jedna sekcja zamiast dwóch i `k_surowe` 20 zamiast 6, więc nie są porównywalne i nie oznaczają regresji.

**Pomiar retrievalu na 172 realnych pytaniach.** Na rozszerzonym zbiorze realnym (`Pomiary/zestaw_realny.json` 63 + `Pomiary/zestaw_realny_llm.json` 109, 0 zł, `Pomiary/POMIAR_R2_RETRIEVAL.md`, `Pomiary/POMIAR_R3_MIKS_STRON.md`) produkcyjna baza `B` (`K=18`, okno 128, `mmarco`) osiąga `cytat 51/172`, `hit@3 86/172` i `hit@8 106/172`. W osobnym eksperymencie A/B rozróżniono domyślny tryb `Auto` (który zachowuje automatyczne przerzuty między sekcjami dla ruchu z domyślnej zakładki) od jawnego kliknięcia `Kupuję` lub `Sprzedaję` (`strona_jawna=true`): na właściwej zakładce blokada przerzutów podnosi `cytat` z `54/172` do `69/172` i `hit@8` z `109/172` do `127/172` (`p = 0.0001`), bez odbierania odpowiedzi użytkownikom zostającym w `Auto`.

**Wiersz o aliasach to inny zestaw.** 77 pytań PL (GOLDEN 50, GOLDEN_SPRZEDAŻ 20, GOLDEN_BEZPIECZEŃSTWO 7), pomiar po dołożeniu słownictwa sytuacyjnego do tekstu retrievalowego. Wobec stanu przed aliasami: źródło na pierwszym miejscu 49 wobec 42, źródło wśród linków 62 wobec 59, trafienie sekcji 70 wobec 60. Jedenaście pytań zyskało poprawny link, zero straciło.

**Znane ograniczenie i przełącznik 3-stanowy.** Trafność kupujący PL i EN (0.700 i 0.760) zostaje wyraźnie pod sprzedażową, bo artykuły o koncie, logowaniu i RODO nakładają się między sekcją kupujących i sprzedających. Na zestawie kupujący PL wszystkie sześć przerzutów na sekcję sprzedaży straciło oczekiwane źródło. Zablokowanie przerzutów podnosi ten wynik do 0.780, ale zabiera trafienia użytkownikowi, który stoi na drugiej zakładce, i tam spada ono do zera (`Pomiary/WYNIK_ZLA_ZAKLADKA.json`). Trójstanowy przełącznik `Auto` / `Kupuję` / `Sprzedaję` (`strona_jawna`) w interfejsie i API zamyka tę lukę: w `Auto` działają przerzuty między sekcjami i Etap 2, a jawny wybór `Kupuję` lub `Sprzedaję` blokuje wybraną sekcję.

**O bramkach.** Wiersz „pytania nie na temat" mierzy cały łańcuch na 26 pytaniach spoza bazy (`OOD_SPOZA_TEMATU` 19 plus `OOD_ALLEGRO_POZA_BAZA` 7). Pozostałe 3 pytania z listy `OOD_DO_AUDYTU` pominięto celowo, bo to sensowne pytania sprzedawcy, na które baza ma odpowiedź, więc ich przepuszczenie nie jest błędem. Rozkład pracy między bramkami: próg rerankera zatrzymuje 17, sędzia kontekstu 8, przecieka 1. Fałszywe odmowy na golden: 4/50.

**Bramka odmowy stoi na sędzim.** Sam próg rerankera zatrzymuje 17 z 26 pytań spoza bazy, resztę łapie sędzia, czyli wywołanie modelu. Gdy sędzia jest niedostępny, zapytanie idzie dalej i trafia do logu jako `bramki_pominiete`, a przeciek rośnie z 1/26 do 9/26. Progiem tej luki nie da się zamknąć: pytania o Allegro, na które baza nie ma odpowiedzi, dostają od rerankera mediany wyższe niż pytania golden (+2.65 wobec +2.61), bo reranker mierzy podobieństwo tematu, nie obecność odpowiedzi.

**Trafność mierzy sam retrieval, nie odpowiedź.** Pozycje 4 i 5 nie zawierały oczekiwanego źródła ani razu na żadnym zestawie PL, czyli top 3 i top 5 dają ten sam wynik.

**Trzy historyczne wiersze o pełnym pipeline zmierzono na Bieliku-11B.** Wyniki 49/50, 40/50 i 40/50 pochodzą sprzed przełączenia modelu odpowiadającego (na `apertus-8b-instruct`) i nie zostały powtórzone. Opisują ten sam łańcuch z innym modelem generującym, więc są historycznym punktem odniesienia, nie stanem bieżącym. GOLDEN ma znane źródło, więc liczy się i odmowa, i trafienie. 50 pytań realnych to ręcznie odsiane pytania o Allegro z `RAG/pytania_realne.jsonl` (5096 wpisów z forum), bez znanego źródła, więc liczy się tylko, czy system w ogóle odpowiedział: 8 odmów sędziego kontekstu, po jednej na bramce rerankera i na „model nie wie".

---

## Jak to działa

```mermaid
flowchart TD
    Q["Pytanie użytkownika"] --> F["Filtry wejścia:<br/>puste / za krótkie / za długie / obcy alfabet / injection / historia"]
    F --> K["Korektor literówek<br/>Damerau i Levenshtein + próg częstości słowa"]
    K --> E["Embedding mmlw<br/>prefiks 'zapytanie: '"]
    E --> H["Pojedyncze wyszukiwanie hybrydowe po obu sekcjach<br/>(strony.agenci_wszystkich_stron: BM25 + FAISS, RRF → 18 kandydatów na sekcję)"]
    H --> RR["Reranker: cross-encoder na parach pytanie/(tytuł + fragment)<br/>okno 128 tokenów → strony.rozstrzygnij (przewaga 0.5 w trybie Auto, blokada przy strona_jawna, top 8 + przytnij_kontekst)"]
    RR --> G1{"Bramka 1<br/>wynik rerankera poniżej progu?"}
    G1 -- tak --> D1["Odmowa etapu 1 (prog_rerank)"]
    G1 -- nie --> G2{"Bramka 2<br/>sędzia LLM: kontekst i pytanie o tym samym temacie?"}
    G2 -- NIE --> D2["Odmowa etapu 1 (sedzia)"]
    G2 -- TAK --> GEN["Generacja: model odpowiadający<br/>system prompt + historia rozmowy + kontekst"]
    GEN --> C["Mapowanie cytatów [n] → źródło, czyszczenie linków"]
    C --> G3{"Bramka 3<br/>pokrycie poniżej progu, model pisze że nie wie<br/>albo odmawia w pierwszych 160 znakach?"}
    G3 -- tak --> D3["Odmowa etapu 1 (pokrycie / odmowa)"]
    G3 -- nie --> A1["Odpowiedź + Źródła"]
    D2 --> S2["Etap 2 (tylko w trybie Auto): ten sam łańcuch na drugiej sekcji<br/>(z wyników wspólnego wyszukiwania)"]
    D3 --> S2
    D1 --> G4{"Bramka 4 (gdy OGOLNA_ON=true)<br/>pytanie o Allegro, temat zablokowany<br/>albo odmowa padła blisko bazy?"}
    S2 -- trafiło --> A2["Odpowiedź + Źródła + nota o zamianie sekcji"]
    S2 -- "znów odmowa" --> G4
    G4 -- tak --> D4["Odmowa, powód z etapu 1"]
    G4 -- nie --> OG["Etap 3 (opcjonalny, w demo wyłączony: OGOLNA_ON=false):<br/>warstwa ogólna, sam model bez kontekstu z bazy"]
    OG --> G5{"Bramka 5<br/>odpowiedź pusta, za długa albo zawiera konkret<br/>(kwota, termin, artykuł prawa, adres, telefon, URL)?"}
    G5 -- tak --> D4
    G5 -- nie --> A3["Krótka odpowiedź ogólna, bez źródeł"]
```

**Trzy niezależne bramki odmowy na pierwszym szczeblu.** Przed wyszukiwaniem odpadają pytania puste, krótsze niż 3 znaki, dłuższe niż 500 oraz próby manipulacji promptem: 95 wzorców injekcji i 3 wzorce podejrzanych adresów w `guards.py` (dopasowywane także po usunięciu znaków formatujących Unicode kategorii `Cf`, odwróceniu homoglyfów cyrylicy, leetspeaku, sklejeniu rozstrzelonych liter i korekcie typoglikemii), uzupełnione o analizę form morfologicznych czasowników przez Morfeusz2 (`rozkaz_po_znaczniku`) oraz kontrolę tur `user` i `assistant` w historii rozmowy. Przed generacją: jeśli żaden fragment nie przekracza progu rerankera, model w ogóle nie jest wołany, a pytania graniczne ocenia osobne, tanie wywołanie modelu. Po generacji liczone jest pokrycie: udział ważonych IDF słów odpowiedzi, które faktycznie występują w kontekście.

**Trzeci szczebel odpowiada bez bazy, ale nigdy o Allegro.** Gdy obie sekcje odmówią (lub etap 1 zatrzyma się na progu rerankera), pytanie trafia do opcjonalnej warstwy ogólnej (`src/ogolna.py`, wyłącznik `OGOLNA_ON`, w konfiguracji demo wyłączony przez `OGOLNA_ON=false`). Ta warstwa odrzuca wszystko, co wygląda na pytanie o Allegro, co dotyka tematu zablokowanego albo co odpadło blisko bazy, a wygenerowaną odpowiedź kasuje, jeśli pada w niej jakikolwiek konkret: kwota, termin, artykuł prawa, adres, telefon albo odnośnik.

**Sędzia pracuje równolegle z generacją.** Pierwsze 40 tokenów czeka w buforze na jego werdykt, więc bramka nie kosztuje czasu do pierwszego tokenu. Gdy bramka po generacji odrzuci odpowiedź, która już poszła do przeglądarki, klient dostaje zdarzenie `reset` i czyści to, co pokazał.

**Warstwa rozmowy przed RAG.** `src/rozmowa.py` klasyfikuje powitania, podziękowania, pytania o samego bota i tury sterujące („prościej", „rozwiń", potwierdzenia) zanim cokolwiek trafi do retrievalu, więc te tury nie zużywają wyszukiwania ani bramek.

**Dane mogą nie opuszczać serwera.** Wyszukiwanie, embeddingi i reranking działają lokalnie. Model generujący też może być lokalny.

---

## Retrieval

| Parametr | Wartość |
|---|---|
| Kandydaci po RRF | `K_SUROWE_SEKCJI` = 18 na sekcję (wspólne zapytanie po `strony.agenci_wszystkich_stron()`) |
| Chunki podawane rerankerowi | `K_SUROWE_SEKCJI` = 18 na sekcję |
| Okno rerankera | `RERANKER_MAX_LEN` = 128 tokenów, w parze tytuł artykułu plus fragment |
| Kontekst do generacji | `K_CHUNKOW_SEKCJI` = 8 po `strony.rozstrzygnij`, przycięte przez `przytnij_kontekst` (margines 4 pkt, minimum 3 chunki) |
| Próg rerankera | PL −4.0 (kalibrowany przy K=18, oknie 128 i czystej tokenizacji BM25), EN −3.6 |
| Próg pokrycia | PL 0.20, EN 0.35 |
| Minimalna przewaga sekcji | `PRZEWAGA_SEKCJI_MIN` = 0.5 |
| Okno historii rozmowy | 3 tury (`OKNO_HISTORII` = 6, limit API `MAX_WPISOW_HISTORII` = 6 wiadomości) |

**Próg zależy od `K_SUROWE_SEKCJI` i okna rerankera.** W `src/lang_config.py` próg dla polskiego wynosi −4.0 (`Pomiary/POMIAR_PROG_GLOBALNY_K18.md`, pomiar dla `K_SUROWE_SEKCJI=18`, `RERANKER_MAX_LEN=128`, `RERANKER_INT8=true` oraz znormalizowanej tokenizacji BM25). Przy −4.0 przechodzi 70/70 pytań golden, 6/7 pytań o przejęcie konta (5/5 z trafionym artykułem), 50/50 pytań z literówkami po `spell.correct` i odpada za darmo 14/19 pytań spoza tematu (przy wcześniejszym −2.75 z kalibracji K=6 spadały 4 trafne pytania: do 69/70 golden, 5/7 bezpieczeństwa i 48/50 literówek).

**Czysta tokenizacja BM25.** `tokenizacja()` w `src/rankings.py` miała dwa błędy: interpunkcja przyklejona do słowa psuła lematyzację, a trigramy liczone były przed zdjęciem polskich znaków. Po poprawce cztery indeksy `.bm25` przebudowano atomowo lokalnie i na serwerze (0 błędnych tokenów), bez przeliczania embeddingów. Na ścieżce hybrydowej z rerankerem (K=18, okno 128, int8, `Pomiary/measure_bm25_tokenizacja.py`) hit@5 na GOLDEN wzrosło z 0.960 do 0.980, na GOLDEN_LITEROWKI z 0.920 do 0.960, a golden sprzedaży zostało na 1.000. Na zestawie realnym (63 pytania z forum, pełna ścieżka produkcji z rozstrzyganiem strony, `Pomiary/measure_realny_pr118.py`) zysk się nie przenosi: hit@3 42/63 w obu wariantach, hit@5 44 wobec 45, w parach jedno pytanie wygrane i jedno przegrane. Poprawka usuwa błąd w kodzie i niczego nie psuje, ale nie podnosi trafności.

**Próg −4.0 na pytaniach realnych.** Na tym samym zestawie realnym, gdzie każde pytanie ma odpowiedź w bazie, próg −4.0 przepuszcza 57/63 pytań wobec 50/63 przy −2.75, a odmowy mimo źródła w kontekście spadają z 7 do 2. Mediana top1 pytań realnych to −1.105 wobec +1.246 na GOLDEN, więc realne pytania leżą dużo bliżej progu niż zestaw strojony. Liczone razem z bramką (pytanie przechodzi próg i źródło jest w top k), stan sprzed PR 118 (stara tokenizacja, −2.75) wobec obecnego daje hit@1 21 → 26, hit@3 39 → 42 (0.619 → 0.667) i hit@5 39 → 43 na 63 pytaniach. Prawie cały zysk pochodzi z progu, a w parach (hit@3: 4 wygrane, 1 przegrana, p 0.375) przy tej próbie nie jest jeszcze istotny statystycznie. Te liczby stawiają użytkownika na zakładce z etykiety pytania. W logu 876 z 887 tur stoi na domyślnej zakładce kupującego, więc pytania sprzedawców przychodzą ze złej strony. Przy wszystkich na zakładce kupującego hit@3 z bramką wynosi 36 → 40 (0.571 → 0.635), hit@1 19 → 25 (w parach 6 wygranych, 0 przegranych, p 0.031), sprzedawcy trafiają 16/28 zamiast 18/28, a na drugą zakładkę przenoszone są 23 pytania z 63. Strona pytań spoza tematu jest zmierzona tylko na zestawach kuratorskich, bo zestaw realny ich nie zawiera.

**Rozstrzyganie sekcji.** Pojedyncze wyszukiwanie hybrydowe (`strony.agenci_wszystkich_stron()`) idzie po obu sekcjach naraz, reranker ocenia kandydatów w oknie 128 tokenów, a `strony.rozstrzygnij` wybiera stronę dopiero po rerankingu. Interfejs i API (`ChatRequest.strona`, `strona_jawna`) rozróżniają domyślny tryb `Auto` (`strona='auto'`, `strona_jawna=false`, wewnętrznie startuje od `kupujacy`) od jawnego wyboru zakładki `Kupuję` lub `Sprzedaję` (`strona_jawna=true`). W trybie `Auto` przełączenie na drugą sekcję wymaga przewagi 0.5 punktu, a gdy etap 1 odpadnie na bramce sędziego, pokrycia lub „model nie wie", etap 2 ponawia bramki i generację na drugiej sekcji z już pobranych wyników. Gdy użytkownik jawnie wybierze `Kupuję` lub `Sprzedaję` (`strona_jawna=true`), `strony.rozstrzygnij(..., zablokowana=true)` blokuje wybraną sekcję, a etap 2 nie jest uruchamiany, więc decyzja użytkownika nie zostaje nadpisana. Opcjonalny etap 3 (`OGOLNA_ON`, w demo `.env` wyłączony) uruchamia się dopiero po odmowie RAG.

**Aliasy retrievalowe.** Chunki wybranych artykułów dostają dopisane słownictwo sytuacyjne (`src/aliasy.py`), doklejane wyłącznie do tekstu idącego do BM25, embeddingu i pary rerankera, nigdy do promptu ani do wyświetlanej treści. Artykuł o odzyskaniu dostępu do konta nie używa ani razu słów „włamał", „przejął", „nieautoryzowany", przez co pięć z siedmiu sformułowań ofiary w ogóle nie wchodziło do szóstki kandydatów. Po aliasie mediana top1 tej rodziny poszła z −1.709 na 0.591, a kolumny OOD w kalibracji progu nie drgnęły.

---

## Dobór technologii

| Element | Wybór | Dlaczego |
|---|---|---|
| Embeddingi | mmlw (PL), multilingual-e5-base (EN) | Trenowany pod polski, łapie znaczenie lepiej niż model wielojęzyczny |
| Baza wektorowa | FAISS | Lokalna, szybka, wystarcza na tej skali |
| Wyszukiwanie po słowach | BM25 + lematyzacja + trigramy | Sam embedding gubił pytania zbudowane wokół konkretnych słów |
| Reranker | mmarco-mMiniLMv2 (118M) | 26x szybszy od bge-v2-m3 przy stracie jednego trafienia; po eksperymencie z tytułem i oknem 192 (3.81x szybszy od 512) produkcyjne okno ustawiono na `RERANKER_MAX_LEN` = 128 |
| Model odpowiadający | konfigurowalny przez `MODEL` | Na 11 realnych pytaniach PL apertus 8B był szybszy od Bielika-11B w 11 parach na 11, mediana 3.45 s wobec 6.54 s, najgorszy przypadek 6.3 s wobec 22.7 s |
| Sędzia kontekstu | Bielik-11B (PL), Olmo-3-7B (EN) | Odpięty od modelu odpowiadającego, decyzja TAK/NIE jest lżejsza niż generacja |

**Sędzia i mail mają własne zmienne.** `SEDZIA_MODEL` oraz `EMAIL_MODEL` są niezależne od `MODEL`. Sędzia celowo, bo decyzja TAK/NIE jest innym zadaniem niż generacja. Szkic maila (`src/agents_mail.py`) czyta `EMAIL_MODEL` i przekazuje go jawnie do klienta (`nowy_klient(model=EMAIL_MODEL)`), więc prefiksy OpenRouter działają spójnie w każdym wywołaniu.

**Router dostawców.** Model z prefiksem `openai/`, `anthropic/`, `google/`, `x-ai/` lub `deepseek/` idzie przez OpenRouter, reszta przez `LLM_BASE_URL`. `src/koszty.py` trzyma cennik wejścia i wyjścia na milion tokenów i sumuje koszt na turę, także dla wywołań sędziego i szkicu maila.

Uzasadnienia z liczbami, razem z wariantami odrzuconymi, są w [DECYZJE.md](DECYZJE.md).

---

## Pomiary wydajności

| Zmiana | Przed | Po |
|---|---|---|
| Reranker (eksperyment historyczny): tytuł w parze, okno 192, k=12 | punkt odniesienia | **3.81x** szybciej, wyższa trafność |
| Reranker: mmarco-mMiniLMv2 zamiast bge-v2-m3 | punkt odniesienia | **26x** szybciej, jedno trafienie mniej |
| Przeliczenie embeddingów po dociągnięciu artykułu | 220 minut na 2121 chunkach | **162 sekundy** (2095 wierszy przepisanych, 26 policzonych, kosinus 1.000 z pełnym przeliczeniem) |
| Przycinanie kontekstu sędziego | 72.7 ms zysku | odrzucone: łamie bramkę przy każdym limicie, domyślnie wyłączone |

**Składanie macierzy zamiast pełnego przeliczania.** Chunk, którego tekst retrievalowy jest identyczny jak w starym korpusie, dostaje swój stary wiersz. Liczone są tylko teksty nowe oraz wszystkie chunki z aliasem, bo o tych drugich nie da się orzec, czy stary wektor powstał już z aliasem. Bezpiecznik: powyżej 40 nowych tekstów skrypt przerywa, bo zmieniło się wtedy więcej niż jeden dociągnięty artykuł.

**Trzy artefakty trzeba odświeżać razem.** `chunks_*.json`, `*.bm25` i `*.faiss` mają osobne cache w pamięci procesu, unieważniane po znaczniku czasu własnego pliku. Zarówno `ranking_faiss`, jak i `ranking_bm25` rzucają jawny `ValueError` przy rozbieżności rozmiaru indeksu względem wczytanych chunków, a osobny test (`tests/test_wektory_pozycyjnie.py`) pilnuje zgodności pozycyjnej wektorów z chunkami.

---

## Bezpieczeństwo i odporność

**Manipulacja promptem.** Filtry wejścia w `src/guards.py` łączą 95 wzorców injekcji, 3 wzorce fałszywych adresów oraz analizę form morfologicznych czasowników w Morfeusz2 (`rozkaz_po_znaczniku`), działającą na znormalizowanych wariantach zapytania (po usunięciu znaków formatujących Unicode kategorii `Cf`, odwróceniu homoglyfów cyrylicy, leetspeaku, sklejeniu rozstrzelonych znaków i korekcie typoglikemii). Funkcja `sprawdz_historie` weryfikuje zarówno tury `user`, jak i `assistant`. Realną obroną pozostaje oparcie odpowiedzi na kontekście i bramka pokrycia. Filtr wzorców to jedna warstwa, nie całość.

**Zamknięte parametry publicznego `/chat` i limit historii.** Publiczny model `ChatRequest` nie udostępnia przełączników wewnętrznych (`bielik_model`, `sedzia`, `ogolna`, `przepisz`, `bez_korekty`), więc klient nie może wyłączyć sędziego, wymusić warstwy ogólnej ani wybrać płatnego modelu. Okno historii zapytania ograniczone jest do `MAX_WPISOW_HISTORII` = 6 wiadomości (3 tury, spójnie z przycinaniem po stronie frontendu). Zestaw testów bezpieczeństwa z audytu: 13/13 zdanych, 0/70 fałszywych blokad na pytaniach golden (`Pomiary/measure_audyt_bezpieczenstwo.py`).

**Logi bez danych osobowych.** `trudne.jsonl` dostaje wyłącznie nierozpoznane pojedyncze słowa, nigdy całe pytanie. Log analityczny zapisuje treść pytania dopiero po redakcji: maile, telefony, numery zamówień i adresy URL idą do `[ukryte]`.

**Limity.** Globalny (domyślnie 15/min, 200/dzień) chroni budżet API, per IP (10/min, 40/dzień) chroni przed pojedynczym nadużywającym klientem. Osobne, luźniejsze progi mają oceny i panel. Wysyłka maila ma własny, najostrzejszy limit, bo to jedyne prawdziwe wywołanie zewnętrzne.

**Awarie nie blokują odpowiedzi, ale zostawiają ślad.** Gdy sędzia albo dane IDF są niedostępne, bramka jest pomijana, a zapytanie odnotowane w logu jako `bramki_pominiete`. Wyniki z niepustą listą `bramki_pominiete` nie trafiają do cache odpowiedzi, a `cache_pobierz` zwraca kopię wpisu. Gdy w oknie 50 zapytań ponad 20 procent ma pominiętą bramkę, serwer krzyczy na stderr. Model główny ma automatyczny fallback na zapasowy, a błąd w `przepisz_zapytanie` wraca bezpiecznie do oryginalnego pytania.

**Panel bez tokenu jest zamknięty, ale zbieranie działa.** Bez `ADMIN_TOKEN` kolejka zgłoszeń i reset statystyk odpowiadają kodem 503, a same zgłoszenia od użytkowników zapisują się dalej. Bez poprawnego nagłówka `x-admin-token` endpoint `/admin/oceny` ukrywa pola `pytanie`, `odpowiedz`, `id_zapytania` i `cechy`, a `/admin/statystyki` zwraca pustą listę `top_pytania`. Reset jest jedyną operacją nieodwracalną, wymaga nagłówka `x-admin-token` i archiwizuje log zamiast go kasować.

**Serwer i kopie zapasowe.** Na VPS wyłączone są `PermitRootLogin` i `PasswordAuthentication`, więc serwer nie przyjmuje logowania na root ani haseł. Administracja idzie przez osobne konto z `sudo` i grupą `docker`. Kopie zapasowe pobiera ograniczone konto `ragbackup`, które czyta wyłącznie `/opt/backup/rag` (uprawnienia 2750) i nie ma dostępu do `docker/.env`. Skrypt `docker/pobierz-backup.ps1` nie ma zaszytego adresu serwera, czyta go ze zmiennej `BACKUP_SERWER`.

---

## API i frontend

Backend: **FastAPI**. `POST /chat` zwraca JSON (odpowiedź, źródła, cytaty), `POST /chat/stream` ten sam proces przez SSE. Poza tym `POST /send-email`, `POST /ocena`, `POST /zgloszenie` oraz `GET /health`. Pod panel: `GET /admin/statystyki`, `/admin/oceny`, `/admin/kolejka`, `/admin/kolejka/eksport`, `/admin/eksport` i `POST /admin/kolejka/odpowiedz`, `/admin/resetuj-statystyki`.

Strumień SSE ma pięć typów zdarzeń: `krok` (co system właśnie robi), `token` (fragment odpowiedzi), `reset` (bramka odrzuciła to, co już poszło do przeglądarki), `wynik` (koniec tury z cytatami) i `blad`. Obsługa `reset` jest w kliencie obowiązkowa.

Każda tura zapisuje do logu analitycznego cechy decyzji: `rerank_top1`, liczbę chunków, `zrodlo_top1`, werdykt sędziego, wartość pokrycia, numer etapu drabiny, wybraną stronę, powód odmowy z listy `prog_rerank`, `sedzia`, `pokrycie`, `model_nie_wie`, `jawna_odmowa`, `brak_generacji`, oraz latencję i koszt tokenów. Panel liczy z tego rozkłady, kwantyle latencji i szeregi dzienne.

Frontend: **Next.js 16 / React 19** (`frontend-next/`, ok. 8.0 tys. linii TSX i TS). Czat ze streamingiem, klikalne cytaty, panel edycji maila z porzuceniem szkicu, 15-sekundowym oknem na cofnięcie wysyłki i korektą po wysłaniu, oraz panel analityczny pod `/admin` z wykresami Recharts. Przeglądarka nie rozmawia z FastAPI bezpośrednio, wszystko idzie przez Route Handlery, więc jeden origin i zero CORS. Route Handler `/api/chat` zwraca JSON 502 przy niedostępnym backendzie i zachowuje rzeczywisty kod oraz `content-type` przy błędach, a klient czatu sprawdza `res.ok` przed odczytem strumienia SSE i przycina wysyłaną historię do 6 ostatnich wiadomości. Fonty w `layout.tsx` ładują podzbiór `latin-ext`, więc polskie znaki nie spadają na font zastępczy.

**Cytaty.** Prompt każe wstawiać odnośniki `[n]` i zabrania gołych adresów URL. Kod wycina linki z tekstu i mapuje `[n]` na źródło. Cytaty służą wyłącznie do wyświetlania, do odmowy używane jest pokrycie, nie obecność `[n]`.

**Podpowiedzi kontekstowe.** Po odpowiedzi generowane są trzy propozycje kolejnych pytań, budowane ze śródtytułów artykułu z pierwszego miejsca, bez wywołania modelu.

**Pamięć rozmowy.** Okno 3 tur. Dopytania wykryte tanim detektorem są przepisywane przez model na samodzielne pytanie przed wyszukiwaniem, więc „a co jeśli sprzedawca nie odpowiada?" po pytaniu o reklamację trafia poprawnie.

---

## Wersja dwujęzyczna i wysyłka maila

Druga, równoległa ścieżka dla klienta anglojęzycznego: własny embedder (`multilingual-e5-base`), własny indeks, własny sędzia i własne progi odmowy (`prog_rerank` −3.6, `prog_pokrycia` 0.35 wobec −4.0 i 0.20 dla polskiego). Językiem steruje detekcja po częstości słów, nie przełącznik, więc pytanie po polsku zawsze dostaje odpowiedź po polsku.

Panel edycji maila ma prawdziwy przycisk wysyłki. Treść idzie do stałej demo-skrzynki sprzedawcy, a na adres klienta trafia wyłącznie potwierdzenie z numerem zgłoszenia, oczyszczoną kategorią (bez znaków sterujących) i klauzulą informacyjną, bez odsyłania surowej treści wiadomości (`tresc`), przez REST Resend i bez SMTP. Bez skonfigurowanego `RESEND_API_KEY` wysyłka zwraca czytelny błąd konfiguracji, nigdy fałszywy sukces. Log serwera zapisuje tylko numer zgłoszenia, kategorię, powód odmowy dostawcy i wynik, nigdy adresu ani treści.

---

## Pętla uczenia z produkcji

Odmowa z powodem z listy `prog_rerank`, `sedzia`, `pokrycie`, `model_nie_wie`, `jawna_odmowa` albo `brak_generacji` może trafić do kolejki zgłoszeń (`RAG/kolejka.jsonl`, dwunastoznakowy identyfikator hex, retencja adresu 30 dni). Panel pozwala oznaczyć zgłoszenie etykietą `luka_w_bazie`, `prog_za_wysoki`, `poza_zakresem` albo `spam`. Dla luki w bazie `src/petla.py` składa listę do przeglądu z propozycją źródła i wynikiem rerankera, `src/dociagnij.py` pobiera brakujący artykuł do korpusu, a `src/zastosuj_przeglad.py` stosuje decyzje człowieka.

Brama adresów w `dociagnij.py`: 184 z 184 prawdziwych adresów pomocy kupującego przechodzą, 7 z 7 adresów o złej głębokości ścieżki, złym hoście lub schemacie `http` jest odrzucanych przed pobraniem.

Pierwsze domknięcie pętli na żywym zgłoszeniu: dociągnięcie brakującego artykułu plus alias podniosło wynik rerankera dla pytania z −3.568 na +2.548.

---

## Struktura repozytorium

```
src/            backend: pipeline, bramki, retrieval, agenci, API, pętla uczenia
frontend-next/  frontend Next.js, czat i panel analityczny
tests/          717 testów jednostkowych, bez wywołań modelu
docker/         compose, Dockerfile API, Caddy, skrypty kopii zapasowych
RAG/            korpus w gicie (chunks*.json, docs*/*.md, zestaw_regresji.json); indeksy i logi poza gitem
Pomiary/        skrypty pomiarowe i raporty (measure_*.py i outputs/ poza gitem)
```

W Gicie śledzone są pliki korpusu `RAG/chunks*.json`, artykuły źródłowe `RAG/docs*/*.md` (`docs/`, `docs_sprzedaz/`, `docs_sprzedaz_en/`) oraz `RAG/zestaw_regresji.json`. Zbudowane indeksy i pliki robocze (`*.bm25`, `*.faiss`, `*.npy`, `*.pkl`, `*.jsonl`, w tym `log_analytics.jsonl`, `kolejka.jsonl` i `trudne.jsonl`) są ignorowane przez Git. Skrypty ETL (scraping, chunking, scalanie korpusu, embedder, budowa indeksów) są w `src/`.

Szczegóły: [DECYZJE.md](DECYZJE.md).
