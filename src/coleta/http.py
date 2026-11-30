"""Cliente HTTP educado com as fontes (T-02, RF-01, RNF-04, RNF-05).

- User-Agent próprio em toda requisição;
- pausa mínima entre chamadas (TCGCSV pede >= 100 ms);
- repetição com espera crescente (1, 2, 4, 8 s) para timeout, erro de rede, 429 e 5xx.

`dormir` e `relogio` são injetáveis para os testes rodarem sem esperar e sem rede.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

import httpx

log = logging.getLogger(__name__)

STATUS_REPETIVEIS = frozenset({429, 500, 502, 503, 504})


class FalhaColeta(RuntimeError):
    """A fonte não entregou uma resposta válida depois das tentativas."""


class ClienteHTTP:
    def __init__(
        self,
        user_agent: str,
        pausa_min: float = 0.1,
        tentativas: int = 5,
        espera_base: float = 1.0,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
        dormir: Callable[[float], None] = time.sleep,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        if not user_agent:
            raise ValueError("User-Agent obrigatório")
        self.pausa_min = pausa_min
        self.tentativas = tentativas
        self.espera_base = espera_base
        self._dormir = dormir
        self._relogio = relogio
        self._ultima: float | None = None
        self.chamadas = 0
        self._client = httpx.Client(
            headers={"User-Agent": user_agent, "Accept": "application/json"},
            timeout=timeout,
            transport=transport,
            follow_redirects=True,
        )

    def _respeitar_pausa(self) -> None:
        if self._ultima is None:
            return
        decorrido = self._relogio() - self._ultima
        if decorrido < self.pausa_min:
            self._dormir(self.pausa_min - decorrido)

    def get(self, url: str) -> httpx.Response:
        """GET com pausa e repetição. Devolve a resposta 2xx ou lança FalhaColeta."""
        ultimo_erro = "sem tentativa"
        for tentativa in range(1, self.tentativas + 1):
            self._respeitar_pausa()
            self.chamadas += 1
            try:
                resposta = self._client.get(url)
            except httpx.TransportError as erro:  # timeout, conexão recusada, DNS
                ultimo_erro = f"{type(erro).__name__}: {erro}"
            else:
                if resposta.is_success:
                    return resposta
                ultimo_erro = f"HTTP {resposta.status_code}"
                if resposta.status_code not in STATUS_REPETIVEIS:
                    raise FalhaColeta(f"{url}: {ultimo_erro} (não repetível)")
            finally:
                self._ultima = self._relogio()  # marca o fim da chamada, com ou sem sucesso
            if tentativa < self.tentativas:
                espera = self.espera_base * 2 ** (tentativa - 1)
                log.warning("tentativa %d/%d falhou (%s); nova tentativa em %.0fs",
                            tentativa, self.tentativas, ultimo_erro, espera)
                self._dormir(espera)
        raise FalhaColeta(f"{url}: {ultimo_erro} após {self.tentativas} tentativas")

    def fechar(self) -> None:
        self._client.close()
