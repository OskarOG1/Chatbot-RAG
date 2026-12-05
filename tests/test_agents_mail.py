from types import SimpleNamespace

import agents_generacja
import agents_mail


class AtrapaKlientaMaila:
    def __init__(self, odpowiedzi, wywolania):
        self.odpowiedzi = odpowiedzi
        self.wywolania = wywolania
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.utworz))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def utworz(self, **kwargs):
        self.wywolania.append(kwargs)
        tekst = self.odpowiedzi.pop(0)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=tekst))], usage=None)


def test_napisz_email_przekazuje_email_model_do_nowy_klient(monkeypatch):
    przekazane_modele = []
    wywolania_chat = []
    odpowiedz = (
        'Szkic wiadomości do sprzedawcy (uzupełnij dane przed wysłaniem):\n\n'
        'Temat: Reklamacja\n\n'
        'Proszę o rozpatrzenie reklamacji.'
    )

    def atrapa_nowy_klient(*args, **kwargs):
        przekazane_modele.append(kwargs.get('model'))
        return AtrapaKlientaMaila([odpowiedz], wywolania_chat)

    monkeypatch.setattr(agents_mail, 'nowy_klient', atrapa_nowy_klient)
    monkeypatch.setattr(agents_mail.koszty, 'dodaj_z_odpowiedzi', lambda *a, **k: None)

    wynik = agents_mail.napisz_email(
        [{'role': 'user', 'content': 'Towar jest uszkodzony.'}],
        [({'tytul': 'Reklamacja', 'tekst': 'Opis procesu.'}, 1.0)],
        lang='pl',
        kategoria='reklamacja',
    )

    assert przekazane_modele == [agents_mail.EMAIL_MODEL]
    assert wywolania_chat[0]['model'] == agents_mail.EMAIL_MODEL
    assert 'Proszę o rozpatrzenie reklamacji.' in wynik['tekst']


def test_napisz_email_ucina_powtorzony_temat_pl_i_en(monkeypatch):
    szkic_pl = (
        'Szkic wiadomości:\n\n'
        'Temat: Pierwszy\n\n'
        'Tresc pierwsza.\n\n'
        'Temat: Drugi\n\n'
        'Tresc powtorzona.'
    )
    szkic_en = (
        'Draft message:\n\n'
        'Subject: First\n\n'
        'First body.\n\n'
        'Subject: Second\n\n'
        'Repeated body.'
    )

    for jezyk, szkic, zostaje, uciete in (
        ('pl', szkic_pl, 'Tresc pierwsza.', 'Drugi'),
        ('en', szkic_en, 'First body.', 'Second'),
    ):
        monkeypatch.setattr(
            agents_mail, 'nowy_klient',
            lambda *a, s=szkic, **k: AtrapaKlientaMaila([s], []),
        )
        monkeypatch.setattr(agents_mail.koszty, 'dodaj_z_odpowiedzi', lambda *a, **k: None)
        wynik = agents_mail.napisz_email(
            [{'role': 'user', 'content': 'Problem.'}],
            [({'tytul': 'Tytul', 'tekst': 'Kontekst.'}, 1.0)],
            lang=jezyk,
            kategoria='reklamacja',
        )
        assert zostaje in wynik['tekst']
        assert uciete not in wynik['tekst']


def test_przepisz_zapytanie_zwraca_oryginal_przy_wyjatku(monkeypatch, capsys):
    class KlientZBlokada:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        @property
        def chat(self):
            def blad(**kwargs):
                raise TimeoutError('limit czasu')
            return SimpleNamespace(completions=SimpleNamespace(create=blad))

    monkeypatch.setattr(agents_generacja, 'nowy_klient', lambda *a, **k: KlientZBlokada())

    wynik = agents_generacja.przepisz_zapytanie(
        'a ile mam czasu?',
        [{'role': 'user', 'content': 'Jak zwrocic towar?'}],
        lang='pl',
    )

    assert wynik == 'a ile mam czasu?'
    ostrzezenie = capsys.readouterr().err
    assert 'TimeoutError' in ostrzezenie


def test_przepisz_zapytanie_bez_historii_nie_wola_klienta(monkeypatch):
    monkeypatch.setattr(
        agents_generacja, 'nowy_klient',
        lambda *a, **k: (_ for _ in ()).throw(AssertionError('klient nie powinien byc wywolany')),
    )
    assert agents_generacja.przepisz_zapytanie('jak zmienic haslo', [], lang='pl') == 'jak zmienic haslo'
