"""T-02 — RF-01, RNF-04, RNF-05: User-Agent, pausa e repetição com espera crescente, sem rede."""

import httpx
import pytest

from coleta.http import ClienteHTTP, FalhaColeta


class Relogio:
    """Relógio falso: só anda quando alguém 'dorme'."""

    def __init__(self):
        self.agora = 0.0
        self.esperas: list[float] = []

    def __call__(self) -> float:
        return self.agora

    def dormir(self, segundos: float) -> None:
        self.esperas.append(round(segundos, 3))
        self.agora += segundos


def cliente_com(respostas, relogio=None, **kw):
    fila = list(respostas)
    vistos = []

    def handler(request: httpx.Request) -> httpx.Response:
        vistos.append(request)
        item = fila.pop(0)
        if isinstance(item, Exception):
            raise item
        return httpx.Response(item, json={"ok": item})

    relogio = relogio or Relogio()
    cliente = ClienteHTTP("colecao-pre/1.0", transport=httpx.MockTransport(handler),
                          dormir=relogio.dormir, relogio=relogio, **kw)
    return cliente, vistos, relogio


def test_envia_user_agent_proprio():
    cliente, vistos, _ = cliente_com([200])
    cliente.get("https://exemplo/x")
    assert vistos[0].headers["User-Agent"] == "colecao-pre/1.0"


def test_503_duas_vezes_depois_200_repete_com_espera_crescente():
    cliente, vistos, relogio = cliente_com([503, 503, 200])
    resposta = cliente.get("https://exemplo/x")
    assert resposta.status_code == 200
    assert len(vistos) == 3
    assert relogio.esperas == [1.0, 2.0]


def test_erro_de_rede_tambem_e_repetido():
    cliente, vistos, _ = cliente_com([httpx.ConnectTimeout("lento"), 200])
    assert cliente.get("https://exemplo/x").status_code == 200
    assert len(vistos) == 2


def test_esgota_tentativas_e_lanca_falha_sem_resposta_inventada():
    cliente, vistos, relogio = cliente_com([503] * 5)
    with pytest.raises(FalhaColeta, match="5 tentativas"):
        cliente.get("https://exemplo/x")
    assert len(vistos) == 5
    assert relogio.esperas == [1.0, 2.0, 4.0, 8.0]


def test_404_nao_e_repetido():
    cliente, vistos, _ = cliente_com([404])
    with pytest.raises(FalhaColeta, match="não repetível"):
        cliente.get("https://exemplo/x")
    assert len(vistos) == 1


def test_pausa_minima_entre_chamadas_consecutivas():
    cliente, _, relogio = cliente_com([200, 200], pausa_min=0.1)
    cliente.get("https://exemplo/a")
    cliente.get("https://exemplo/b")
    assert relogio.esperas == [0.1]
