"""Gravacao e reproducao das ferramentas (o "seam" da Onda 0).

Troca `nucleo.rodar` e `tem_executavel` por uma versao que:
- no modo GRAVAR: roda de verdade e guarda (comando, codigo, stdout, stderr, arquivos produzidos);
- no modo REPRODUZIR: devolve o que foi guardado, sem Docker, sem SDK e sem rede.

A chave de cada chamada e o COMANDO NORMALIZADO, nunca a posicao: os caminhos temporarios viram
marcadores (<ALVO>, <SAIDA>...) e as variaveis de ambiente que mudam a saida (o idioma do SDK) entram
na chave. Uma chamada que nao estava gravada falha alto, com o comando: reproducao que inventa
resposta seria o mesmo defeito que a Onda 1 corrige no produto (MOD-001).

Na gravacao, os segredos plantados e qualquer coisa com formato de token sao trocados por um marcador,
e o caminho do perfil do usuario vira <HOME>. A gravacao vai para o repositorio: ela nao pode ter
segredo (mesmo falso: o gitleaks do depsnitch pegaria) nem dado pessoal.

O Opengrep (ADR-0063) e um binario baixado para o cache, nao uma imagem: na gravacao a pasta dele entra no PATH e o
comando gravado e so `opengrep`; na reproducao nada e baixado. As regras do depsnitch viram <REGRAS_SAST>.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from depsnitch import ferramentas, nucleo, opengrep

ENV_NA_CHAVE = ("DOTNET_CLI_UI_LANGUAGE",)
MARCA_SEGREDO = "REDIGIDO-NA-GRAVACAO"
# formato de token que nao pode ir para a gravacao, mesmo que nao seja um dos plantados
_TOKEN = re.compile(r"(gl" r"pat-[0-9A-Za-z_\-]{20}|gh" r"p_[0-9A-Za-z]{36})")


def canonica(chave: str) -> str:
    """A chave sem o que muda de um sistema para outro (AB#78). No Windows o caminho tem tres formas (`<ALVO>`, com
    barra invertida; `<ALVO_POSIX>`; `<ALVO_JSON>`, com a barra dobrada); no Linux as tres sao a mesma, e o marcador
    escolhido seria outro. Para achar a chamada gravada, as tres viram `<ALVO>` e toda barra invertida vira `/`. So a
    chave muda: a resposta gravada continua com os marcadores de cada forma, para ser desfeita certo."""
    return re.sub(r"<([A-Z][A-Z_]*?)_(?:JSON|POSIX)>", r"<\1>", chave).replace("\\\\", "/").replace("\\", "/")


# Depois de um marcador de caminho, os pedacos separados por barra invertida (`\\`, ou `\\\\` dentro de JSON).
_CAMINHO_DO_WINDOWS = re.compile(r"(<[A-Z][A-Z_]*>)((?:(?:\\\\|\\)[^\\\s\"'<>|:*?]+)+)")


def caminhos_do_windows_para_o_linux(texto: str) -> str:
    """Gravacao feita no Windows, reproduzida no Linux (AB#78): o caminho que comeca num marcador (`<ALVO>\\src\\Fx`)
    passa a ter `/`, como a ferramenta teria escrito no Linux. O resto do texto (escape de JSON, regex) fica igual."""
    return _CAMINHO_DO_WINDOWS.sub(lambda m: m[1] + m[2].replace("\\\\", "/").replace("\\", "/"), texto)


class GravacaoAusente(AssertionError):
    pass


class Gravador:
    """Use como contexto: `with Gravador(arquivo, modo, caminhos, segredos): ...`.

    `caminhos` mapeia marcador -> caminho real desta execucao, por exemplo {"ALVO": clone}.
    """

    def __init__(self, arquivo: Path, modo: str, caminhos: dict[str, Path], segredos: list[str] = ()):
        assert modo in ("gravar", "reproduzir"), modo
        self.arquivo = Path(arquivo)
        self.modo = modo
        self.segredos = [s for s in segredos if s]
        self.trocas = self._montar_trocas(caminhos)
        self.entradas: dict[str, dict] = {}
        self.observacoes: dict[str, str] = {}
        self.usadas: set[str] = set()
        if modo == "reproduzir":
            dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
            self.entradas = {canonica(e["chave"]): e for e in dados["chamadas"]}
            self.observacoes = dados.get("observacoes", {})

    # ------------------------------------------------------------------ normalizacao
    @staticmethod
    def _montar_trocas(caminhos: dict[str, Path]) -> list[tuple[str, str]]:
        trocas: list[tuple[str, str]] = []
        for nome, p in caminhos.items():
            p = Path(p)
            trocas += [
                (str(p).replace("\\", "\\\\"), f"<{nome}_JSON>"),
                (str(p), f"<{nome}>"),
                (p.as_posix(), f"<{nome}_POSIX>"),
            ]
        regras = opengrep.REGRAS
        # o opengrep poe a pasta de regras na frente do id, com pontos: "Pasta.Sub.depsnitch.regras_sast.<id>"
        pontos = ".".join(re.sub(r"[^\w-]", "", parte) for parte in regras.parts[1:])
        trocas += [(pontos, "<REGRAS_SAST_PONTOS>")]
        trocas += [(str(regras).replace("\\", "\\\\"), "<REGRAS_SAST_JSON>"), (str(regras), "<REGRAS_SAST>"),
                   (regras.as_posix(), "<REGRAS_SAST_POSIX>")]
        casa = Path.home()
        trocas += [(str(casa).replace("\\", "\\\\"), "<HOME_JSON>"), (str(casa), "<HOME>"), (casa.as_posix(), "<HOME_POSIX>")]
        # o mais longo primeiro: o clone fica dentro do %TEMP%, que fica dentro do perfil
        return sorted(trocas, key=lambda t: -len(t[0]))

    def normalizar(self, texto: str) -> str:
        for real, marca in self.trocas:
            texto = texto.replace(real, marca)
        return texto

    def desnormalizar(self, texto: str) -> str:
        if os.sep == "/":
            texto = caminhos_do_windows_para_o_linux(texto)
        for real, marca in sorted(self.trocas, key=lambda t: -len(t[1])):
            if "HOME" in marca:
                continue  # <HOME> fica como marcador: a reproducao nao precisa do perfil de ninguem
            texto = texto.replace(marca, real)
        return texto

    def _limpar(self, texto: str) -> str:
        texto = self.normalizar(texto)
        for s in self.segredos:
            texto = texto.replace(s, MARCA_SEGREDO)
        texto = _TOKEN.sub(MARCA_SEGREDO, texto)
        usuario = os.environ.get("USERNAME") or os.environ.get("USER") or ""
        if len(usuario) >= 3:
            texto = re.sub(rf"(?<![A-Za-z0-9]){re.escape(usuario)}(?![A-Za-z0-9])", "<USUARIO>", texto)
        return texto

    def chave(self, cmd: list[str]) -> str:
        env = {k: os.environ[k] for k in ENV_NA_CHAVE if os.environ.get(k)}
        return canonica(json.dumps({"cmd": [self.normalizar(str(c)) for c in cmd], "env": env}, ensure_ascii=False))

    # ------------------------------------------------------------------ trocas
    def _rodar(self, cmd, cwd=None, timeout=nucleo.TIMEOUT_PADRAO):
        k = self.chave(cmd)
        if self.modo == "reproduzir":
            e = self.entradas.get(k)
            if e is None:
                raise GravacaoAusente(f"chamada nao gravada (regrave o cenario): {k}")
            self.usadas.add(k)
            for rel, texto in e.get("arquivos", {}).items():
                destino = Path(self.desnormalizar(rel))
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_text(self.desnormalizar(texto), encoding="utf-8")
            return nucleo.Saida(e["codigo"], self.desnormalizar(e["out"]), self.desnormalizar(e["err"]),
                                e["duracao_s"], e["expirou"])
        s = self._rodar_original(cmd, cwd=cwd, timeout=timeout)
        e = {"chave": k, "codigo": s.codigo, "out": self._limpar(s.out), "err": self._limpar(s.err),
             "duracao_s": round(s.duracao_s, 1), "expirou": s.expirou, "arquivos": self._arquivos_produzidos(cmd)}
        self.entradas[k] = e
        return s

    def _arquivos_produzidos(self, cmd) -> dict[str, str]:
        """Arquivo que a ferramenta escreve e o depsnitch le depois.

        - SBOM: `-o <dir> -f <nome>`;
        - TRX do `dotnet test` (gates, ADR-0013): `--logger trx;LogFileName=<nome> --results-directory <dir>`.
        """
        cmd = [str(c) for c in cmd]
        candidatos = []
        if "-o" in cmd and "-f" in cmd:
            candidatos.append(Path(cmd[cmd.index("-o") + 1]) / cmd[cmd.index("-f") + 1])
        if "--results-directory" in cmd:
            nome = next((c.split("LogFileName=", 1)[1] for c in cmd if "LogFileName=" in c), None)
            if nome:
                candidatos.append(Path(cmd[cmd.index("--results-directory") + 1]) / nome)
        return {self.normalizar(str(p)): self._sem_maquina(self._limpar(p.read_text(encoding="utf-8", errors="replace")))
                for p in candidatos if p.exists()}

    @staticmethod
    def _sem_maquina(texto: str) -> str:
        """O TRX traz usuario do dominio e nome da maquina em atributos: nao vao para o repositorio.

        So para XML (TRX): os marcadores (<ALVO>, <USUARIO>...) viram &lt;...&gt;, senao o XML fica
        invalido e a reproducao le "sem TRX" (medido na 1a regravacao da Fase 4). O depsnitch so le os
        contadores, entao o caminho nao precisa ser restaurado.
        """
        if not texto.lstrip("﻿").startswith("<?xml"):
            return texto
        texto = re.sub(r'runUser="[^"]*"', 'runUser="USUARIO"', texto)
        texto = re.sub(r'name="[^"@]*@[^"]*"', 'name="USUARIO@MAQUINA"', texto)  # nome do TestRun
        texto = re.sub(r'computerName="[^"]*"', 'computerName="MAQUINA"', texto)
        # `runDeploymentRoot` e "<usuario>_<maquina>_<data>", e `storage` e o caminho do .dll em minusculas, que a
        # troca do caminho do clone (sensivel a maiusculas) nao pega. Achados em 30/11/2026, ja no repositorio.
        texto = re.sub(r'runDeploymentRoot="[^"]*"', 'runDeploymentRoot="USUARIO_MAQUINA"', texto)
        texto = re.sub(r'storage="[^"]*[\\/]([^"\\/]+)"', r'storage="\1"', texto)
        return re.sub(r"<([A-Z][A-Z_]+)>", r"&lt;\1&gt;", texto)

    def _tem_executavel(self, nome: str) -> bool:
        k = json.dumps({"executavel": nome})
        if self.modo == "reproduzir":
            e = self.entradas.get(k)
            if e is None:
                raise GravacaoAusente(f"consulta de executavel nao gravada: {nome}")
            self.usadas.add(k)
            return e["existe"]
        existe = self._tem_original(nome)
        self.entradas[k] = {"chave": k, "existe": existe}
        return existe

    def observar(self, nome: str, valor: str | None) -> str | None:
        """Registra (gravar) ou devolve (reproduzir) um fato observado fora das ferramentas."""
        if self.modo == "gravar":
            self.observacoes[nome] = self._limpar(valor) if valor is not None else None
        return self.observacoes.get(nome)

    def __enter__(self):
        self._rodar_original = nucleo.rodar
        self._tem_original = nucleo.tem_executavel
        self._antes = (nucleo.rodar, ferramentas.rodar, nucleo.tem_executavel, ferramentas.tem_executavel)
        nucleo.rodar = ferramentas.rodar = self._rodar
        nucleo.tem_executavel = ferramentas.tem_executavel = self._tem_executavel
        self._obter_original, self._path_original = opengrep.obter, os.environ.get("PATH", "")
        if self.modo == "gravar":
            exe, motivo = self._obter_original()
            if exe is None:
                raise RuntimeError(f"a gravacao precisa do opengrep: {motivo}")
            os.environ["PATH"] = str(exe.parent) + os.pathsep + self._path_original
        opengrep.obter = lambda: (Path(opengrep.NOME), "")
        return self

    def __exit__(self, *exc):
        nucleo.rodar, ferramentas.rodar, nucleo.tem_executavel, ferramentas.tem_executavel = self._antes
        opengrep.obter = self._obter_original
        os.environ["PATH"] = self._path_original
        if self.modo == "gravar" and exc[0] is None:
            self.salvar()
        return False

    def salvar(self) -> None:
        texto = json.dumps({"chamadas": sorted(self.entradas.values(), key=lambda e: e["chave"]),
                            "observacoes": self.observacoes}, ensure_ascii=False, indent=1)
        vazou = [s[:6] + "…" for s in self.segredos if s in texto] + (["formato de token"] if _TOKEN.search(texto) else [])
        if vazou:
            raise AssertionError(f"a gravacao teria segredo ({vazou}); nada foi salvo")
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        self.arquivo.write_text(texto + "\n", encoding="utf-8", newline="\n")
