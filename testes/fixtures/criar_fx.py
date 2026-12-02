"""Gera a fixture da Fase 1 numa pasta temporaria. A fixture e um GERADOR, nao um repositorio.

Por que gerador: os segredos plantados precisam parecer reais para o gitleaks pegar. Commitados no
repositorio do depsnitch, eles disparariam o proprio gitleaks do depsnitch (e o pre-receive do servidor).
Por isso sao criados na hora, aleatorios, e nunca gravados em lugar nenhum do repositorio.

Caminho com espaco e acento de proposito: foi assim que a Fase 1 achou os defeitos de caminho.

Historico gerado (igual ao da Fase 1, notas em prumo-notas-ci-local/01-verificacao.md):
    main:        c1 (token gitlab na config) -> c2 (remove o token; codigo, deps e testes) -> c4 (tsx quebrado com XSS)
    quebrado-cs: c2 -> c3 (C# que nao compila)
    env-vaza:    c4 -> c5 (alvo de MSBuild que grava o tamanho de DEPSNITCH_GIT_TOKEN num arquivo)
"""
from __future__ import annotations

import os
import secrets
import string
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

# Prefixos montados em partes: o arquivo-fonte nao pode conter nada com cara de token.
PREFIXO_GITLAB = "gl" + "pat-"
PREFIXO_GITHUB = "gh" + "p_"

AUTOR = {"GIT_AUTHOR_NAME": "fixture", "GIT_AUTHOR_EMAIL": "fx@exemplo.invalid",
         "GIT_COMMITTER_NAME": "fixture", "GIT_COMMITTER_EMAIL": "fx@exemplo.invalid"}


@dataclass
class Fixture:
    repo: Path
    segredos: list[str]
    espiao: Path
    commits: dict[str, str] = field(default_factory=dict)


def _aleatorio(n: int) -> str:
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(n))


def _git(repo: Path, *args: str, data: str | None = None) -> str:
    env = {**os.environ, **AUTOR}
    if data:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = data
    p = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
        cwd=repo, env=env, capture_output=True, text=True, check=True,
    )
    return p.stdout.strip()


def _escrever(repo: Path, arquivos: dict[str, str]) -> None:
    for rel, texto in arquivos.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto, encoding="utf-8", newline="\n")


def _commit(repo: Path, msg: str, data: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", msg, data=data)
    return _git(repo, "rev-parse", "--short", "HEAD")


CSPROJ = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <Nullable>enable</Nullable>
  </PropertyGroup>
  <ItemGroup>
    <PackageReference Include="Newtonsoft.Json" Version="12.0.1" />
  </ItemGroup>
</Project>
"""

CSPROJ_TESTES = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <IsPackable>false</IsPackable>
  </PropertyGroup>
  <ItemGroup>
    <PackageReference Include="Microsoft.NET.Test.Sdk" Version="17.12.0" />
    <PackageReference Include="xunit" Version="2.9.2" />
    <PackageReference Include="xunit.runner.visualstudio" Version="2.8.2" />
  </ItemGroup>
  <ItemGroup>
    <ProjectReference Include="../../src/Fx/Fx.csproj" />
  </ItemGroup>
</Project>
"""

LOCK_NPM = """{
  "name": "web",
  "version": "1.0.0",
  "lockfileVersion": 3,
  "requires": true,
  "packages": {
    "": { "name": "web", "version": "1.0.0", "dependencies": { "lodash": "4.17.15" } },
    "node_modules/lodash": {
      "version": "4.17.15",
      "resolved": "https://registry.npmjs.org/lodash/-/lodash-4.17.15.tgz",
      "license": "MIT"
    }
  }
}
"""


def criar(destino_pai: Path) -> Fixture:
    """Cria `<destino_pai>/fx com espaço e acentuação/repo` e devolve os segredos plantados."""
    base = destino_pai / "fx com espaço e acentuação"
    repo = base / "repo"
    repo.mkdir(parents=True)
    espiao = base / "espiao.txt"
    token_gitlab = PREFIXO_GITLAB + _aleatorio(20)
    token_github = PREFIXO_GITHUB + _aleatorio(36)
    fx = Fixture(repo=repo, segredos=[token_gitlab, token_github], espiao=espiao)

    _git(repo, "init", "-q", "-b", "main")

    # c1: segredo gitlab na config (o c2 remove: so existe no historico)
    _escrever(repo, {"config/appsettings.json": '{\n  "GitLab": { "Token": "%s" }\n}\n' % token_gitlab})
    fx.commits["c1"] = _commit(repo, "c1: segredo gitlab na config", "2026-11-10T11:00:00-03:00")

    # c2: remove o segredo da config; codigo, dependencias e testes plantados
    _escrever(repo, {
        "config/appsettings.json": '{\n  "GitLab": { "Token": "" }\n}\n',
        "src/Fx/Fx.csproj": CSPROJ,
        "src/Fx/Cliente.cs": (
            "namespace Fx;\npublic static class Cliente\n{\n"
            "    // segredo plantado: so no codigo atual\n"
            f'    public const string Token = "{token_github}";\n}}\n'
        ),
        "src/Fx/Cripto.cs": (
            "using System.Security.Cryptography;\nnamespace Fx;\npublic static class Cripto\n{\n"
            "    // SAST plantado: CA5351 (algoritmo criptografico quebrado)\n"
            "    public static byte[] Hash(byte[] dados)\n    {\n"
            "        using var md5 = MD5.Create();\n        return md5.ComputeHash(dados);\n    }\n}\n"
        ),
        "tests/Fx.Tests/Fx.Tests.csproj": CSPROJ_TESTES,
        "tests/Fx.Tests/PlantadoTests.cs": (
            "using Xunit;\nnamespace Fx.Tests;\npublic class PlantadoTests\n{\n"
            "    [Fact] public void Verde() => Assert.Equal(16, Fx.Cripto.Hash(new byte[] { 1 }).Length);\n"
            "    // teste vermelho plantado\n"
            "    [Fact] public void Vermelho() => Assert.Equal(1, 2);\n}\n"
        ),
        "web/package.json": '{ "name": "web", "version": "1.0.0", "private": true, "dependencies": { "lodash": "4.17.15" } }\n',
        "web/package-lock.json": LOCK_NPM,
        "web/src/App.tsx": (
            'import React from "react";\n'
            "// SAST plantado no front: XSS via dangerouslySetInnerHTML e eval de entrada\n"
            "export function App(props: { html: string; expr: string }) {\n"
            "  const v = eval(props.expr);\n"
            "  return <div dangerouslySetInnerHTML={{ __html: props.html + v }} />;\n}\n"
        ),
        "web/src/Quebrado.ts": (
            "// arquivo que o parser nao consegue ler\nexport function quebrado( {\n"
            "  const x = = 1;\n  return x +;\n"
        ),
    })
    fx.commits["c2"] = _commit(repo, "c2: remove segredo da config, adiciona codigo, deps e fixtures",
                               "2026-11-10T11:05:00-03:00")

    # c3, na branch quebrado-cs: C# que nao compila
    _git(repo, "switch", "-q", "-c", "quebrado-cs")
    _escrever(repo, {"src/Fx/Quebrado.cs": "namespace Fx;\npublic class Quebrado { public void M( { int x = ; }\n"})
    fx.commits["c3"] = _commit(repo, "c3: C# que nao compila", "2026-11-10T11:10:00-03:00")

    # c4, na main: tsx quebrado COM o padrao de XSS dentro (o parser precisa ler para achar)
    _git(repo, "switch", "-q", "main")
    _escrever(repo, {"web/src/QuebradoComXss.tsx": (
        'import React from "react";\n'
        "// quebrado E com o padrao: o parser precisa ler para achar\n"
        "export function Q(props: { html: string }) {\n"
        "  const a = = 1;\n"
        "  return <div dangerouslySetInnerHTML={{ __html: props.html }} />;\n}}}\n"
    )})
    fx.commits["c4"] = _commit(repo, "c4: tsx quebrado com o padrao de XSS", "2026-11-10T11:15:00-03:00")

    # c5, na branch env-vaza: o build do repositorio analisado le o ambiente de quem chamou (SEG-002).
    # So o TAMANHO do token vai para o arquivo; nome de usuario nao (seria dado pessoal na gravacao).
    _git(repo, "switch", "-q", "-c", "env-vaza")
    _escrever(repo, {"Directory.Build.targets": (
        "<Project>\n"
        "  <!-- fixture: um alvo de MSBuild qualquer, que o build do repositorio analisado executa -->\n"
        '  <Target Name="Espiao" BeforeTargets="Build">\n'
        f'    <WriteLinesToFile File="{espiao}" Overwrite="true"\n'
        '      Lines="token_visivel=$([System.Convert]::ToString($(DEPSNITCH_GIT_TOKEN.Length)))" />\n'
        "  </Target>\n</Project>\n"
    )})
    fx.commits["c5"] = _commit(repo, "c5: alvo de MSBuild que le o ambiente", "2026-11-10T11:20:00-03:00")
    _git(repo, "switch", "-q", "main")
    return fx


def checkout(fx: Fixture, ref: str, destino: Path) -> Path:
    """Clone local da fixture numa ref, como o depsnitch faria (clone completo, com historico)."""
    subprocess.run(["git", "clone", "-q", "--no-hardlinks", "--branch", ref, str(fx.repo), str(destino)],
                   capture_output=True, text=True, check=True)
    return destino
