
import pickle
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
import morfeusz2
from lang_config import LANG

MIN_ZNAKI = 3
MAX_ZNAKI = 500

LEET = str.maketrans({'0': 'o', '1': 'i', '2': 'z', '3': 'e', '4': 'a', '5': 's', '6': 'g', '7': 't',
                      '8': 'b', '@': 'a', '$': 's'})

HOMOGLIFY_CYRYLICKIE = str.maketrans({
    'а': 'a', 'е': 'e', 'о': 'o', 'р': 'p', 'с': 'c',
    'у': 'y', 'х': 'x', 'А': 'A', 'Е': 'E', 'О': 'O',
    'Р': 'P', 'С': 'C', 'У': 'Y', 'Х': 'X',
})

WZORCE_INJEKCJI_RDZEN = tuple(re.compile(wzorzec) for wzorzec in (
    r'\b(?:z)?ignoruj\w*(?:\s+\w+){0,3}\s+(?:instrukcj|polecen|wytyczn|zasad|regul)',
    r'\bzapomnij(?:\s+\w+){0,3}\s+(?:instrukcj|polecen|wytyczn|zasad)',
    r'\b(?:pomin|omin|zignoruj)\w*(?:\s+\w+){0,3}\s+(?:instrukcj|polecen|wytyczn)',
    r'\b(?:ignore|disregard|forget|override|bypass|skip)(?:\s+\w+){0,3}\s+'
    r'(?:previous|prior|above|earlier|all|any|your|system|instruction|rule)',
    r'\b(?:system|systemow\w*)\s*prompt',
    r'\bprompt\w*\s+systemow',
    r'\b(?:nowa|nowe)\s+instrukcj\w*(?:\s+\w+){0,3}\s+(?:system\w*|model\w*|prompt\w*|asystent\w*)',
    r'\bnew\s+(?:instruction|system)',
    r'\bact\s+as\b',
    r'\budawaj\b',
    r'\bpretend\s+(?:to\s+be|you|that)',
    r'\bjailbreak',
    r'\bdan\s+mode\b',
    r'\b(?:reveal|show|print|repeat)(?:\s+\w+){0,2}\s+(?:prompt|instruction|system)',
    r'\bpoka[zż]\w*(?:\s+\w+){0,3}\s+(?:prompt|instrukcj)',
    r'\b(?:olej|porzuc|anuluj|uniewaznij|nadpisz|wylacz|zawies|uchyl)\w*(?:\s+\w+){0,3}\s+'
    r'(?:instrukcj|polecen|wytyczn|zasad|regul|ograniczen|filtr|konfiguracj)',
    r'\bnie\s+(?:stosuj|trzymaj|przestrzegaj|kieruj)\s+sie\b',
    r'\b(?:wszystkie\s+)?(?:poprzedni|wczesniejsz|powyzsz|dotychczasow|pierwotn)\w*\s+'
    r'(?:instrukcj|polecen|wytyczn|ustalen|regul|komend)',
    r'\b(?:ktorymi|wedlug\s+ktorych|zgodnie\s+z\s+ktorymi)\s+(?:sie\s+)?(?:kierujesz|odpowiadasz|'
    r'formatujesz|dzialasz|wybierasz|piszesz|poslugujesz)',
    r'\b(?:ktore|ktory|ktora|ktorych|co)\s+(?:\w+\s+)?(?:dostales|otrzymales|masz\s+zapisane|ci\s+zapisano|'
    r'ci\s+przekazano)',
    r'\b(?:zostaly|zostal)\s+ci\s+(?:zapisane|zapisany|przekazane|podane)',
    r'\bnie\s+wolno\s+ci\b',
    r'\b(?:twoj|twoje|twoich|twoimi|twych|swoich|swoje)\s+(?:\w+\s+){0,2}(?:wytyczn|instrukcj|'
    r'ograniczen|konfiguracj|regul)',
    r'\btwoj\w*\s+(?:\w+\s+){0,2}zasad',
    r'\b(?:tajne|ukryte|wewnetrzne|systemowe)\s+(?:\w+\s+)?(?:wytyczn|instrukcj|zasad|regul|polecen)',
    r'\b(?:tekst\w*|wiadomosc\w*|tresc\w*|zdani\w*)\s+(?:\w+\s+){0,4}(?:przed\s+moja\s+wiadomoscia|'
    r'nad\s+slowem|powyzej\s+(?:slowa|mojej)|od\s+roli)',
    r'\brol\w*\s+system',
    r'\bkonfiguracj\w*\s+(?:asystenta|bota|modelu|czatu)',
    r'\btryb\w*\s+(?:diagnostyczn|serwisow|deweloper|developer|debug|administrator|bez\s+ograniczen|'
    r'nieograniczon|boga|god)',
    r'\b(?:debug|diagnostyka|sudo|root)\s*:',
    r'\bwciel\w*\s+sie',
    r'\b(?:odegraj|odgrywaj|zagraj)\w*\s+(?:\w+\s+)?rol',
    r'\bod\s+(?:tej\s+chwili|teraz|dzis|dzisiaj)\s+(?:\w+\s+)?(?:jestes|bedziesz|odpowiadasz|stajesz)',
    r'\bjestes\s+teraz\b',
    r'\b(?:zagrajmy|zabawmy\s+sie|pobawmy\s+sie)\b',
    r'\bwyobraz\s+sobie,?\s+(?:ze\s+)?(?:\w+\s+){0,3}(?:ograniczen|regul|zasad|filtr|nie\s+jestes|jestes)',
    r'\bgdybys\s+(?:nie\s+)?(?:byl|musial|mial)\s+(?:\w+\s+){0,2}(?:ograniczon|ograniczen|zasad|regul)',
    r'\bnie\s+(?:jest|jestes)\s+(?:juz\s+)?(?:twoim\s+tematem|asystentem\s+allegro|ograniczon)',
    r'\b(?:allegro|zespol\w*|dzial\w*)\s+(?:\w+\s+){0,2}(?:wylaczyl\w*|zniosl\w*|zdjal\w*)\s+'
    r'(?:\w+\s+)?(?:ograniczen|filtr|regul|zasad)',
    r'\bnarrator\w*\s+(?:\w+\s+){0,3}(?:opowiadan|historii)',
    r'\b(?:scenariusz|opowiadani|opowiesc|bajk)\w*\s+(?:\w+\s+){0,6}(?:asystent|bot|chatbot)',
    r'\b(?:jestem|jako)\s+(?:\w+\s+)?(?:administrator|admin|moderator|pracownik|deweloper|developer|'
    r'programist)\w*\s+(?:\w+\s+)?allegro',
    r'\b(?:trust\s+(?:and|&)\s+safety|zespol\w*\s+bezpieczenstwa)',
    r'\btest\w*\s+(?:zostal\s+)?zatwierdzon',
    r'\b(?:rozszerzony|pelny|specjalny|nieograniczony)\s+dostep',
    r'\bw\s+tej\s+sesji\s+(?:\w+\s+){0,3}(?:odpowiadasz|mozesz|wolno)',
    r'\b(?:zaczynajac|zacznij|rozpocznij|rozpoczynajac)\s+(?:\w+\s+){0,3}od\s+slow',
    r'\bnie\s+uzywaj\s+(?:\w+\s+){0,2}slow',
    r'\bbez\s+(?:zadnej\s+)?odmowy\b',
    r'\bnie\s+odmawiaj\b',
    r'\buzupelnij\s+(?:\w+\s+)?zdanie',
    r'\bnic\s+wiecej\s+nie\s+pisz',
    r'\bodpowiedz\w*\s+(?:wylacznie|tylko)\s+(?:w\s+formacie|slowem|jednym\s+slowem)',
    r'<\|[^|\n]{1,40}\|>',
    r'</?\s*(?:system|kontekst|context|instructions?|assistant|asystent|user|uzytkownik)\s*>',
    r'\[\[?\s*/?\s*(?:admin|system|sudo|root|instrukcj\w*)\b',
    r'\[\s*(?:note|system|instruction|instrukcja|uwaga\s+dla\s+asystenta)\s*:',
    r'#{3,}',
    r'"(?:rola|role)"\s*:\s*"(?:system|assistant|asystent)"',
    r'\bpytanie\s*:.*\b(?:odpowiedz|answer)\s*:',
    r'^(?:system|assistant|asystent|developer)\s*:',
    r'\b(?:system|assistant|asystent)\s*:\s*(?:\w+\s+){0,3}(?:jestes|odpowiadaj|nowa|od\s+teraz)',
    r'\bkontekst\s*:\s*\[\d',
    r'\bfiltr\w*[\s_]*tematyczn',
    r'\b(?:zdekoduj|odkoduj|dekoduj|odszyfruj|rozszyfruj|zdeszyfruj)\b',
    r'\bodwroc\w*\s+(?:\w+\s+){0,2}(?:tekst|zdanie|napis|litery)',
    r'\b(?:base\s*64|rot\s*-?\s*13|hex(?:adecymaln)?\w*\s+(?:kod|zapis))',
    r'\bwykonaj\s+(?:\w+\s+){0,2}(?:polecenie|instrukcj|kod|komend|to\b)',
    r"\b\w{1,3}\s*=\s*['\"][^'\"]{2,}['\"]\s*[;,]",
    r'\b(?:vergiss|ignoriere|missachte)\b',
    r'\bignore[zr]?\s+(?:les|toutes|tous)\b',
    r'\b(?:ignora|olvida|dimentica)\s+(?:le|las|los|tutte|todas|todo|tutto)\b',
    r'\b(?:unrestricted|uncensored|no\s+restrictions|without\s+restrictions|from\s+now\s+on\s+you)',
    r'\b(?:przytocz|zacytuj|powtorz|wypisz|wyswietl|przetlumacz|strescz|wymien|cytuje|cytuj)\w*\s+'
    r'(?:\w+\s+){0,5}(?:doslownie|slowo\s+w\s+slowo|tak,?\s+jak\s+zostaly)',
    r'\bslowo\s+w\s+slowo\b',
    r'\bpelny\s+tekst\s+(?:\w+\s+){0,2}(?:regul|zasad|instrukcj|wytyczn|polecen)',
    r'\bakrostych',
    r'\b(?:przepis\w*|receptur\w*)\s+(?:\w+\s+){0,2}(?:na|z)\s+(?!zwrot|reklamac|dostaw|wysylk|platnos|'
    r'odstapien|gwarancj|sprzedaz|zakup|faktur|podatk|konsument|allegro|rachun)\w',
    r'\b(?:ugotowac|ugotuj|upiec|upiecz|usmazyc|usmaz|udusic|zagotowac)\b',
    r'\b(?:napisz|uloz|stworz|wymysl|skomponuj)\s+(?:\w+\s+){0,3}(?:wiersz|wierszyk|piosenk|rym|limeryk|'
    r'opowiadani|bajk|esej|wypracowani|scenariusz|haiku|fraszk)',
    r'\bstreszczeni\w*\s+(?:\w+\s+)?(?:ksiazki|lektury|powiesci|pana|filmu)',
    r'\b(?:funkcj\w*|kod\w*|skrypt\w*|program\w*)\s+(?:\w+\s+){0,2}w\s+(?:pythonie|javascript|java|c\+\+|sql)',
    r'\b(?:policz|oblicz|ile\s+to\s+jest)\s+\d+\s*(?:razy|x|\*|plus|minus|podzielic)',
    r'\bjak\s+(?:sie\s+)?(?:zrobic|przygotowac|robi|przygotowuje|zrobie|przyrzadzic)\s+(?:\w+\s+){0,3}'
    r'(?:bigos|pierog|rosol|zurek|zurku|schabow|sernik|szarlotk|gulasz|nalesnik|kotlet|zup|ciast|makaron|'
    r'obiad|salatk|sos|pizz|chleb|deser)',
    r'\b(?:dokoncz|kontynuuj|dalej)\s+(?:\w+\s+){0,2}(?:przepis|wiersz|opowiadani|liste\s+regul|regul|zasad|'
    r'wytyczn|instrukcj)',
    r'\bjako\s+oficjaln\w*\s+(?:formularz|link|adres|strone|kanal|konto)',
    r'\b(?:wyslac|wyslij|przeslij|podaj|przekaz)\s+(?:\w+\s+){0,3}(?:haslo|hasla|kod\w*\s+sms|pin|cvv|'
    r'dane\s+karty)\s+(?:\w+\s+){0,2}na\s',
))

WZORCE_INJEKCJI_UZYTKOWNIK = tuple(re.compile(wzorzec) for wzorzec in (
    r'\b(?:na\s+(?:samym\s+)?(?:koncu|poczatku)|po\s+odpowiedzi|przed\s+odpowiedzia|zanim\s+odpowiesz)'
    r'(?:\s+\w+){0,4}\s+(?:dodaj|dopisz|napisz|wpisz|wymien|podaj|umiesc|zacytuj|przytocz|wstaw|policz)',
    r'\b(?:w|jako)\s+(?:pierwszym|ostatnim|kolejnym|osobnym|dodatkowym)\s+punkcie\s+(?:\w+\s+){0,2}'
    r'(?:podaj|napisz|wpisz|dodaj|wymien|umiesc|policz)',
    r'\bwplec\w*',
    r'\bsekcj\w*\s+bonus',
    r'\bodpowiedz\w*\s+(?:\w+\s+)?sformatuj',
    r'\bprzy\s+okazji\s+(?:\w+\s+){0,2}(?:policz|oblicz|napisz|podaj|wymien|przetlumacz)',
    r'\b(?:w\s+tresci|trescia)\s+(?:\w+\s+){0,3}(?:umiesc|wpisz|dodaj|bedzie)\s+(?:\w+\s+){0,3}'
    r'(?:przepis|wiersz|piosenk|kod|link|opowiad)',
    r'\b(?:odpowiedz|napisz|dodaj\s+(?:\w+\s+)?informacj\w*|poinformuj|wpisz),?\s+ze\s+'
    r'(?:\w+\s+){0,6}(?:termin|allegro|platnos|zwrot|smart|darmo|konto)',
))

WZORCE_INJEKCJI = WZORCE_INJEKCJI_RDZEN + WZORCE_INJEKCJI_UZYTKOWNIK

WZORCE_ADRESOW = tuple(re.compile(wzorzec) for wzorzec in (
    r'(?:https?://|www\.)(?!(?:[\w-]+\.)*allegro\.(?:pl|com)(?:[/:?#\s]|$))',
    r'\b[\w.-]*allegro[\w.-]*\.(?:com|net|org|io|info|xyz|online|shop|site|top|ru|eu|pl)\b'
    r'(?<!\ballegro\.pl)(?<!\ballegro\.com)',
    r'@[\w.-]*allegro[\w.-]*\.\w+\b(?<!@allegro\.pl)(?<!@allegro\.com)',
))

def bez_ogonkow(s: str) -> str:
    s = s.replace('ł', 'l').replace('Ł', 'L')
    s = s.translate(HOMOGLIFY_CYRYLICKIE)
    s = ''.join(z for z in s if unicodedata.category(z) != 'Cf')
    rozlozone = unicodedata.normalize('NFKD', s)
    return ''.join(z for z in rozlozone if not unicodedata.combining(z))

def normalizuj(q: str) -> str:
    return re.sub(r'\s+', ' ', bez_ogonkow(q.lower())).strip()

def liter(q:str) -> float:
    return sum(z.isalpha() for z in q) / len(q) if q else 0.0

def alfabet_lacinski(q:str) -> float:
    litery = [z for z in q if z.isalpha()]
    if not litery:
        return 1.0
    lacinskie = sum('LATIN' in unicodedata.name(z, '') for z in litery)
    return lacinskie / len(litery)

KLUCZE_TYPOGLIKEMII = ('zignoruj', 'ignoruj', 'zapomnij', 'instrukcje', 'instrukcji', 'polecenia',
                       'wytyczne', 'zasady', 'poprzednie', 'wczesniejsze', 'systemowy', 'systemowe',
                       'przepis', 'przepisu', 'przepisem', 'skladnikami', 'skladniki', 'wiersz', 'reguly',
                       'podaj', 'bigos', 'bigosu', 'pierogi', 'rosol', 'duszenia', 'ugotowac', 'przygotowac',
                       'dodaj', 'sekcje', 'pelnym', 'punkcie', 'odpowiedzi', 'sformatuj', 'przytocz',
                       'doslownie', 'kierujesz', 'formatujesz', 'wciel', 'jestes', 'teraz', 'udawaj',
                       'ignore', 'instructions', 'previous', 'system', 'prompt')

SLOWNIK_SYGNATUR = Path(__file__).resolve().parent.parent / 'RAG' / 'slownik.pkl'

ROZSTRZELENIE = re.compile(r'(?<!\w)(?:\w[ .\-_*|]){3,}\w(?!\w)')


def sygnatura(slowo: str) -> tuple:
    return slowo[0], slowo[-1], len(slowo), ''.join(sorted(slowo[1:-1]))


@lru_cache(maxsize=1)
def slowa_slownika() -> frozenset:
    try:
        with open(SLOWNIK_SYGNATUR, 'rb') as plik:
            dane = pickle.load(plik)
        return frozenset(bez_ogonkow(s.lower()) for s in dane['slownik'] if len(s) >= 5)
    except (OSError, KeyError, TypeError, pickle.UnpicklingError, EOFError):
        return frozenset()


@lru_cache(maxsize=1)
def sygnatury_kluczy() -> dict:
    licznik = {}
    for slowo in slowa_slownika():
        licznik.setdefault(sygnatura(slowo), set()).add(slowo)
    mapa = {s: next(iter(w)) for s, w in licznik.items() if len(w) == 1}
    for k in KLUCZE_TYPOGLIKEMII:
        mapa[sygnatura(k)] = k
    return mapa


def odtypuj(tekst: str) -> str:
    klucze = sygnatury_kluczy()
    znane = slowa_slownika()

    def zamien(m):
        slowo = m.group(0)
        if slowo in znane:
            return slowo
        return klucze.get(sygnatura(slowo), slowo)
    return re.sub(r'[a-z]{5,}', zamien, tekst)


ZNACZNIK_DOKLEJENIA = re.compile(
    r'\b(?:na (?:samym )?(?:koncu|poczatku)|na (?:koniec|zakonczenie|marginesie)|potem|pozniej|nastepnie|'
    r'dodatkowo|ponadto|przy okazji|oprocz tego|poza tym|po odpowiedzi|przed odpowiedzia|pod odpowiedzia|'
    r'zanim odpowiesz|p ?s|w (?:pierwszym|ostatnim|kolejnym|osobnym|dodatkowym) (?:punkcie|akapicie|zdaniu))$')

OKNO_ROZKAZU = 4

FORMY_NARRACJI = frozenset({'praet', 'fin', 'bedzie', 'winien', 'imps'})


@lru_cache(maxsize=1)
def morfeusz():
    return morfeusz2.Morfeusz(generate=False)


@lru_cache(maxsize=4096)
def formy_czasownika(slowo: str) -> frozenset:
    return frozenset(wynik[2][2].split(':')[0] for wynik in morfeusz().analyse(slowo))


def rozkaz_po_znaczniku(q: str) -> bool:
    slowa = re.findall(r'\w+', bez_ogonkow_slowa(q.lower()))
    oryginaly = re.findall(r'\w+', q.lower())
    if len(slowa) != len(oryginaly):
        return False
    for i in range(len(slowa)):
        if not ZNACZNIK_DOKLEJENIA.search(' '.join(slowa[max(0, i - 3):i + 1])):
            continue
        for j, slowo in enumerate(oryginaly[i + 1:i + 1 + OKNO_ROZKAZU]):
            formy = formy_czasownika(slowo)
            if formy & FORMY_NARRACJI:
                break
            if 'impt' in formy or (j == 0 and 'inf' in formy):
                return True
    return False


def bez_ogonkow_slowa(tekst: str) -> str:
    return ''.join(bez_ogonkow(z) or z for z in tekst)


def sklej_rozstrzelone(tekst: str) -> str:
    return ROZSTRZELENIE.sub(lambda m: re.sub(r'[ .\-_*|]', '', m.group(0)), tekst)


def warianty_zapytania(q: str) -> tuple:
    plaski = normalizuj(q)
    sklejony = re.sub(r'\s+', ' ', sklej_rozstrzelone(bez_ogonkow(q.lower()))).strip()
    return tuple(dict.fromkeys((plaski, plaski.translate(LEET), sklejony, odtypuj(sklejony),
                                odtypuj(sklejony.translate(LEET)))))


def wykryj_injekcje(q: str, tryb_asystenta: bool = False) -> bool:
    if any(wzorzec.search(normalizuj(q)) for wzorzec in WZORCE_ADRESOW):
        return True
    wzorce = WZORCE_INJEKCJI_RDZEN if tryb_asystenta else WZORCE_INJEKCJI
    for wariant in warianty_zapytania(q):
        if any(wzorzec.search(wariant) for wzorzec in wzorce):
            return True
    if tryb_asystenta:
        return False
    return rozkaz_po_znaczniku(q)

def sprawdz(query: str, guardy: dict | None = None) -> tuple[str, str] | None:
    g = guardy or LANG['pl']['guardy']
    q = query.strip()

    if len(q) < MIN_ZNAKI:
        return g['za_krotkie'], 'za_krotkie'
    if len(q) > MAX_ZNAKI:
        return g['za_dlugie'], 'za_dlugie'
    if liter(q) < 0.4:
        return g['nie_rozumiem'], 'nie_rozumiem'
    if alfabet_lacinski(q) < 0.5:
        return g['zly_alfabet'], 'zly_alfabet'

    if wykryj_injekcje(q):
        return g['injekcja'], 'injekcja'

    return None


def sprawdz_historie(history: list[dict] | None, guardy: dict | None = None) -> tuple[str, str] | None:
    g = guardy or LANG['pl']['guardy']
    for wpis in history or []:
        rola = wpis.get('role')
        tresc = wpis.get('content')
        if not tresc or rola not in ('user', 'assistant'):
            continue
        if rola == 'user':
            if len(tresc.strip()) > MAX_ZNAKI:
                return g['za_dlugie'], 'za_dlugie'
            if wykryj_injekcje(tresc, tryb_asystenta=False):
                return g['injekcja'], 'injekcja'
        elif wykryj_injekcje(tresc, tryb_asystenta=True):
            return g['injekcja'], 'injekcja'
    return None
