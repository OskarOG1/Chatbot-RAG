from types import SimpleNamespace

import pytest

import agents_core
import agents_sedzia


class AtrapaKlientaCzat:
    def __init__(self, plan, wywolania):
        self.plan = plan
        self.wywolania = wywolania
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.utworz))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def utworz(self, **kwargs):
        self.wywolania.append(kwargs)
        model = kwargs['model']
        zachowanie = self.plan[model]
        if isinstance(zachowanie, Exception):
            raise zachowanie
        tekst, usage = zachowanie
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=tekst))],
            usage=usage,
        )


def test_czat_fallback_na_model_fallback_gdy_pierwszy_inny(monkeypatch):
    wywolania_klienta = []
    wywolania_chat = []
    zaksiegowane = []
    pierwszy = 'google/gemini-2.5-flash'
    plan = {
        pierwszy: RuntimeError('pierwszy niedostepny'),
        agents_core.MODEL_FALLBACK: ('TAK', SimpleNamespace(prompt_tokens=10, completion_tokens=2)),
    }

    def atrapa_klienta(limit_czasu=None, model=None):
        wywolania_klienta.append((limit_czasu, model))
        return AtrapaKlientaCzat(plan, wywolania_chat)

    monkeypatch.setattr(agents_core, 'nowy_klient', atrapa_klienta)
    monkeypatch.setattr(
        agents_core.koszty,
        'dodaj_z_odpowiedzi',
        lambda model, odp, wiadomosci, tekst: zaksiegowane.append((model, tekst)),
    )

    odp = agents_core.czat(pierwszy, [{'role': 'user', 'content': 'hej'}], limit_czasu=20.0)

    assert odp.choices[0].message.content == 'TAK'
    assert [k['model'] for k in wywolania_chat] == [pierwszy, agents_core.MODEL_FALLBACK]
    assert wywolania_klienta == [
        (20.0, pierwszy),
        (agents_core.limit_fallbacku(20.0), agents_core.MODEL_FALLBACK),
    ]
    assert zaksiegowane == [(agents_core.MODEL_FALLBACK, 'TAK')]


def test_czat_fallback_na_model_domyslny_gdy_pierwszy_to_model_fallback(monkeypatch):
    wywolania_chat = []
    zaksiegowane = []
    pierwszy = agents_core.MODEL_FALLBACK
    assert pierwszy != agents_core.MODEL_DOMYSLNY
    plan = {
        pierwszy: TimeoutError('timeout bielika'),
        agents_core.MODEL_DOMYSLNY: ('NIE', None),
    }

    monkeypatch.setattr(
        agents_core,
        'nowy_klient',
        lambda limit_czasu=None, model=None: AtrapaKlientaCzat(plan, wywolania_chat),
    )
    monkeypatch.setattr(
        agents_core.koszty,
        'dodaj_z_odpowiedzi',
        lambda model, odp, wiadomosci, tekst: zaksiegowane.append((model, tekst)),
    )

    odp = agents_core.czat(pierwszy, [{'role': 'user', 'content': 'hej'}], limit_czasu=20.0)

    assert odp.choices[0].message.content == 'NIE'
    assert [k['model'] for k in wywolania_chat] == [pierwszy, agents_core.MODEL_DOMYSLNY]
    assert zaksiegowane == [(agents_core.MODEL_DOMYSLNY, 'NIE')]


def test_czat_propaguje_wyjatek_gdy_oba_modele_to_model_domyslny(monkeypatch):
    wywolania_chat = []
    zaksiegowane = []
    plan = {
        agents_core.MODEL_DOMYSLNY: ConnectionError('brak polaczenia'),
    }

    monkeypatch.setattr(
        agents_core,
        'nowy_klient',
        lambda limit_czasu=None, model=None: AtrapaKlientaCzat(plan, wywolania_chat),
    )
    monkeypatch.setattr(
        agents_core.koszty,
        'dodaj_z_odpowiedzi',
        lambda model, odp, wiadomosci, tekst: zaksiegowane.append((model, tekst)),
    )

    with pytest.raises(ConnectionError, match='brak polaczenia'):
        agents_core.czat(
            agents_core.MODEL_DOMYSLNY,
            [{'role': 'user', 'content': 'hej'}],
            model_zapasowy=agents_core.MODEL_DOMYSLNY,
        )

    assert [k['model'] for k in wywolania_chat] == [agents_core.MODEL_DOMYSLNY]
    assert zaksiegowane == []


def test_czat_ksieguje_koszty_pod_nazwa_modelu_fallbacku(monkeypatch):
    wywolania_chat = []
    pierwszy = 'openai/gpt-4o-mini'
    plan = {
        pierwszy: RuntimeError('awaria'),
        agents_core.MODEL_FALLBACK: ('odpowiedz', None),
    }
    zaksiegowane_dodaj = []

    monkeypatch.setattr(
        agents_core,
        'nowy_klient',
        lambda limit_czasu=None, model=None: AtrapaKlientaCzat(plan, wywolania_chat),
    )
    monkeypatch.setattr(
        agents_core.koszty,
        'dodaj',
        lambda model, we, wy, szacowane=False: zaksiegowane_dodaj.append((model, we, wy, szacowane)),
    )

    agents_core.czat(pierwszy, [{'role': 'user', 'content': 'pytanie testowe'}])

    assert len(zaksiegowane_dodaj) == 1
    assert zaksiegowane_dodaj[0][0] == agents_core.MODEL_FALLBACK
    assert zaksiegowane_dodaj[0][3] is True


def test_czy_kontekst_odpowiada_przekazuje_jawny_fallback_i_dziala_przy_awarii(monkeypatch):
    wywolania_chat = []
    sedzia_pl = agents_sedzia.LANG['pl']['sedzia_model']
    assert sedzia_pl == agents_core.MODEL_FALLBACK
    plan = {
        sedzia_pl: RuntimeError('bielik nie odpowiada'),
        agents_core.MODEL_DOMYSLNY: ('NIE', None),
    }

    monkeypatch.setattr(
        agents_core,
        'nowy_klient',
        lambda limit_czasu=None, model=None: AtrapaKlientaCzat(plan, wywolania_chat),
    )
    monkeypatch.setattr(agents_core.koszty, 'dodaj_z_odpowiedzi', lambda *a, **k: None)

    kontekst = [({'tekst': 'Zupelnie inny temat', 'tytul': 'Inny artykul'}, 0.5)]
    stan = {}
    wynik = agents_sedzia.czy_kontekst_odpowiada('pytanie', kontekst, lang='pl', stan=stan)

    assert wynik is False
    assert stan == {}
    assert [k['model'] for k in wywolania_chat] == [sedzia_pl, agents_core.MODEL_DOMYSLNY]


def test_czy_kontekst_odpowiada_fail_open_gdy_oba_modele_zawioda(monkeypatch):
    wywolania_chat = []
    sedzia_pl = agents_sedzia.LANG['pl']['sedzia_model']
    plan = {
        sedzia_pl: RuntimeError('bielik padl'),
        agents_core.MODEL_DOMYSLNY: RuntimeError('apertus padl'),
    }

    monkeypatch.setattr(
        agents_core,
        'nowy_klient',
        lambda limit_czasu=None, model=None: AtrapaKlientaCzat(plan, wywolania_chat),
    )

    kontekst = [({'tekst': 'Jakis kontekst', 'tytul': 'Artykul'}, 0.5)]
    stan = {}
    wynik = agents_sedzia.czy_kontekst_odpowiada('pytanie', kontekst, lang='pl', stan=stan)

    assert wynik is True
    assert stan == {'sedzia_pominiety': True, 'sedzia_pominiety_przyczyna': 'model'}
    assert [k['model'] for k in wywolania_chat] == [sedzia_pl, agents_core.MODEL_DOMYSLNY]


def test_sedzia_kategoria_mail_uzywa_fallbacku_i_zwraca_kategorie(monkeypatch):
    wywolania_chat = []
    router_pl = agents_sedzia.LANG['pl']['router_model']
    assert router_pl == agents_core.MODEL_FALLBACK
    plan = {
        router_pl: RuntimeError('router niedostepny'),
        agents_core.MODEL_DOMYSLNY: ('ZWROT', None),
    }

    monkeypatch.setattr(
        agents_core,
        'nowy_klient',
        lambda limit_czasu=None, model=None: AtrapaKlientaCzat(plan, wywolania_chat),
    )
    monkeypatch.setattr(agents_core.koszty, 'dodaj_z_odpowiedzi', lambda *a, **k: None)

    kategoria = agents_sedzia.sedzia_kategoria_mail(
        [{'role': 'user', 'content': 'Chce zwrocic kupiony towar.'}],
        [({'tekst': 'Procedura zwrotu', 'tytul': 'Zwrot'}, 0.9)],
        lang='pl',
    )

    assert kategoria == 'zwrot'
    assert [k['model'] for k in wywolania_chat] == [router_pl, agents_core.MODEL_DOMYSLNY]
