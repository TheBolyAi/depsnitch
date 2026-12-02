"""Aviso de projeto em versao do .NET que ja saiu de suporte (AB#10924, ADR-0035).

Versao fora de suporte nao recebe correcao de seguranca. Aqui o depsnitch le a versao de cada `.csproj` e avisa,
por projeto, quando o suporte ja acabou, com a data.

As datas sao as da politica de suporte da Microsoft, copiadas para a tabela abaixo. A corrida nao consulta a
rede para isso: o aviso e o mesmo em qualquer maquina. O preco e manter a tabela (ver `CONFERIDA_EM`).

Tudo aqui e funcao pura, menos `conferir`, que le os `.csproj` do clone.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from .nucleo import Achado, Severidade

REGRA = "dotnet-sem-suporte"
FONTE = "https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core"
CONFERIDA_EM = date(2026, 11, 30)        # o dia em que a tabela foi comparada com a pagina da FONTE

# Fim do suporte de cada versao, como a FONTE da. Versao nova: acrescente a linha e troque CONFERIDA_EM.
FIM_DO_SUPORTE: dict[str, date] = {
    "net11.0": date(2028, 11, 14),
    "net10.0": date(2028, 11, 14),
    "net9.0": date(2026, 11, 10),
    "net8.0": date(2026, 11, 10),
    "net7.0": date(2024, 5, 14),
    "net6.0": date(2024, 11, 12),
    "net5.0": date(2022, 5, 10),
    "netcoreapp3.1": date(2022, 12, 13),
    "netcoreapp3.0": date(2020, 3, 3),
    "netcoreapp2.2": date(2019, 12, 23),
    "netcoreapp2.1": date(2021, 8, 21),
    "netcoreapp2.0": date(2018, 10, 1),
    "netcoreapp1.1": date(2019, 6, 27),
    "netcoreapp1.0": date(2019, 6, 27),
}

_MODERNO = re.compile(r"^net(\d+)\.(\d+)$")
_CORE = re.compile(r"^netcoreapp(\d+\.\d+)$")
_OUTRA_FAMILIA = re.compile(r"^(netstandard|net[1-4]\d{1,2}$|net4\.|uap|xamarin|mono|sl|wp|portable)")


def versao(tfm: str) -> str | None:
    """A versao do .NET de um `TargetFramework`, como chave da tabela. None quando nao e .NET 5+ nem .NET Core.

    `net8.0-windows10.0.19041` e `net8.0`: o que vem depois do hifen e a plataforma. `netstandard2.0` e `net48`
    (.NET Framework) tem outra politica de suporte e ficam de fora.
    """
    base = (tfm or "").strip().lower().split("-", 1)[0]
    if not base or _OUTRA_FAMILIA.match(base):
        return None
    if _MODERNO.match(base) and int(_MODERNO.match(base)[1]) >= 5:
        return base
    return base if _CORE.match(base) else None


def nome(chave: str) -> str:
    """`net8.0` -> `.NET 8`; `netcoreapp3.1` -> `.NET Core 3.1`."""
    m = _MODERNO.match(chave)
    if m:
        return f".NET {m[1]}" if m[2] == "0" else f".NET {m[1]}.{m[2]}"
    m = _CORE.match(chave)
    return f".NET Core {m[1]}" if m else chave


def dia(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def com_suporte(hoje: date) -> list[str]:
    """As versoes que ainda tem suporte em `hoje`, da mais nova para a mais velha."""
    vivas = [c for c, fim in FIM_DO_SUPORTE.items() if fim >= hoje and _MODERNO.match(c)]
    return sorted(vivas, key=lambda c: int(_MODERNO.match(c)[1]), reverse=True)


# --------------------------------------------------------------------------- ler o .csproj
_TFM = re.compile(r"<TargetFrameworks?(?:\s[^>]*)?>([^<]*)</TargetFrameworks?>", re.IGNORECASE)
_VARIAVEL = re.compile(r"\$\((\w+)\)")


def _propriedade(nome_da_prop: str, textos: list[str]) -> str | None:
    for texto in textos:
        m = re.search(rf"<{re.escape(nome_da_prop)}(?:\s[^>]*)?>([^<]*)</{re.escape(nome_da_prop)}>", texto, re.IGNORECASE)
        if m:
            return m[1].strip()
    return None


def frameworks(csproj: str, props: list[str] = ()) -> list[str] | None:
    """Os `TargetFramework` de um projeto, lidos do texto do `.csproj` e dos `Directory.Build.props` acima dele.

    Le o que esta escrito, sem rodar o MSBuild: `$(Nome)` e trocado se a propriedade estiver num desses arquivos.
    None quando nao da para saber (nao declarado, ou variavel que nao se resolve): o depsnitch nao adivinha.
    """
    textos = [csproj, *props]
    bruto = next((m[1] for t in textos for m in [_TFM.search(t)] if m), None)
    if bruto is None:
        return None
    for _ in range(5):                                   # variavel que aponta para variavel
        pendentes = _VARIAVEL.findall(bruto)
        if not pendentes:
            break
        for prop in pendentes:
            valor = _propriedade(prop, textos)
            if valor is None:
                return None
            bruto = bruto.replace(f"$({prop})", valor)
    if _VARIAVEL.search(bruto):
        return None
    lidos = [f.strip() for f in bruto.split(";") if f.strip()]
    return lidos or None


# --------------------------------------------------------------------------- o aviso
def achado(projeto: str, arquivo: str, chave: str, hoje: date) -> Achado | None:
    """O aviso de um projeto numa versao. None se a versao tem suporte ou nao esta na tabela."""
    fim = FIM_DO_SUPORTE.get(chave)
    if fim is None or fim >= hoje:
        return None
    vivas = com_suporte(hoje)
    para = (f"Versões com suporte hoje: {', '.join(f'{nome(c)} (até {dia(FIM_DO_SUPORTE[c])})' for c in vivas)}."
            if vivas else "A tabela do depsnitch não tem versão com suporte hoje: ela precisa ser atualizada.")
    return Achado("depsnitch-suporte", "dependencias", Severidade.MEDIA,
                  f"{projeto}: {nome(chave)} sem suporte desde {dia(fim)}", arquivo=arquivo, regra=REGRA,
                  detalhe=f"O projeto usa `{chave}`. Desde {dia(fim)} essa versão não recebe correção de segurança. {para}",
                  dados={"projeto": projeto, "versao": chave, "fimDoSuporte": fim.isoformat()})


def conferir(alvo: Path, csprojs: list[Path], hoje: date | None = None) -> tuple[list[Achado], list[str], list[str]]:
    """Confere os projetos do clone. Devolve (avisos, projetos que nao deu para ler, versoes fora da tabela).

    Projeto de outra familia (`netstandard`, .NET Framework) nao entra em lista nenhuma: nao e assunto deste aviso.
    """
    hoje = hoje or date.today()
    avisos: list[Achado] = []
    ilegiveis: list[str] = []
    desconhecidas: set[str] = set()
    for csproj in sorted(csprojs):
        relativo = csproj.relative_to(alvo).as_posix()
        try:
            texto = csproj.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            ilegiveis.append(relativo)
            continue
        props = []
        for pasta in [csproj.parent, *csproj.parent.parents]:
            arquivo = pasta / "Directory.Build.props"
            if arquivo.is_file():
                props.append(arquivo.read_text(encoding="utf-8-sig", errors="replace"))
            if pasta == alvo:
                break
        lidos = frameworks(texto, props)
        if lidos is None:
            ilegiveis.append(relativo)
            continue
        for tfm in lidos:
            chave = versao(tfm)
            if chave is None:
                continue
            if chave not in FIM_DO_SUPORTE:
                desconhecidas.add(chave)
                continue
            aviso = achado(csproj.stem, relativo, chave, hoje)
            if aviso:
                avisos.append(aviso)
    return avisos, ilegiveis, sorted(desconhecidas)


def observacao(ilegiveis: list[str], desconhecidas: list[str]) -> str:
    """O que a etapa diz quando o aviso nao cobriu tudo. "" quando cobriu."""
    partes = []
    if ilegiveis:
        partes.append(f"Versão do .NET: não deu para ler em {len(ilegiveis)} projeto(s) ({', '.join(ilegiveis[:5])}"
                      + (f" e mais {len(ilegiveis) - 5}" if len(ilegiveis) > 5 else "") + "); esses ficaram sem a conferência de suporte.")
    if desconhecidas:
        partes.append(f"Versão do .NET que a tabela do depsnitch não conhece: {', '.join(desconhecidas)}. "
                      f"A tabela foi conferida em {dia(CONFERIDA_EM)} e precisa ser atualizada.")
    return " ".join(partes)
