# syntax=docker/dockerfile:1
#
# A imagem do depsnitch (docs/imagem.md). Construir da raiz do repositorio:
#
#   docker build -f imagem/Dockerfile -t depsnitch:local --build-arg DEPSNITCH_COMMIT=$(git rev-parse HEAD) .
#
# Tudo o que entra aqui tem versao fixa. Imagem de base: por digest. Programa baixado: conferido por SHA-256.
# Subir uma versao e uma mudanca com teste: troque a versao E o SHA-256 (ou o digest) juntos.
# So linux/amd64 por enquanto: os SHA-256 abaixo sao os dos binarios amd64.

ARG SDK=mcr.microsoft.com/dotnet/sdk:10.0@sha256:046c6df62a10abcd536338aeefa0aba0faa63d028f35250e50ef62feb2a034db

# ---- os runtimes das versoes antigas do .NET: so para RODAR os testes de produto que ainda esta nelas.
#      O SDK 10 compila todas; rodar o teste exige o runtime da versao. As quatro ja sairam de suporte.
FROM mcr.microsoft.com/dotnet/aspnet:6.0@sha256:e70c493f8af7f95bf459cb2b15c7e7a6173228929c2b7a9a6836b19377890e78 AS net6
FROM mcr.microsoft.com/dotnet/aspnet:7.0@sha256:c7d9ee6cd01afe9aa80642e577c7cec9f5d87f88e5d70bd36fd61072079bc55b AS net7
FROM mcr.microsoft.com/dotnet/aspnet:8.0@sha256:dccacae9e0e103b5d3ba5fbe442dd8d3316b990cd8f2ec9be0a0ec9db0c0e520 AS net8
FROM mcr.microsoft.com/dotnet/aspnet:9.0@sha256:22db800f670f4c21327f463df2a0bc8f0947b44f58c13e582ab4ed7e34310f3e AS net9

# ---- os programas baixados, cada um conferido antes de entrar
FROM ${SDK} AS programas
ARG GITLEAKS_VERSAO=8.30.1
ARG GITLEAKS_SHA256=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
ARG OSV_VERSAO=1.9.1
ARG OSV_SHA256=c52d68f857d9aa6d6a2e98fcf0fda9e75307d59ee1fe1db26ffc588f1c5fda33
# o Opengrep da etapa sast (ADR-0063): a mesma versao e o mesmo SHA-256 de depsnitch/opengrep.py
ARG OPENGREP_VERSAO=2.1.0
ARG OPENGREP_SHA256=d6a68a84c01a3d8ee933f60847decf1b4d0fd7791a26833b32b95922baf28974
RUN set -eu; mkdir /programas; cd /tmp; \
    curl -fsSL -o gitleaks.tgz "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSAO}/gitleaks_${GITLEAKS_VERSAO}_linux_x64.tar.gz"; \
    echo "${GITLEAKS_SHA256}  gitleaks.tgz" | sha256sum -c -; \
    tar -xzf gitleaks.tgz -C /programas gitleaks; \
    curl -fsSL -o /programas/osv-scanner "https://github.com/google/osv-scanner/releases/download/v${OSV_VERSAO}/osv-scanner_linux_amd64"; \
    echo "${OSV_SHA256}  /programas/osv-scanner" | sha256sum -c -; \
    curl -fsSL -o /programas/opengrep "https://github.com/opengrep/opengrep/releases/download/v${OPENGREP_VERSAO}/opengrep_linux_x86"; \
    echo "${OPENGREP_SHA256}  /programas/opengrep" | sha256sum -c -; \
    chmod 0755 /programas/gitleaks /programas/osv-scanner /programas/opengrep

# ---- a imagem
FROM ${SDK}
ARG CYCLONEDX_VERSAO=5.5.0
ARG COVERLET_VERSAO=10.0.1
ARG DEPSNITCH_COMMIT=""

COPY --from=net6 /usr/share/dotnet/shared /usr/share/dotnet/shared
COPY --from=net7 /usr/share/dotnet/shared /usr/share/dotnet/shared
COPY --from=net8 /usr/share/dotnet/shared /usr/share/dotnet/shared
COPY --from=net9 /usr/share/dotnet/shared /usr/share/dotnet/shared
COPY --from=programas /programas/ /usr/local/bin/

RUN set -eu; apt-get update; \
    apt-get install -y --no-install-recommends python3 python3-venv git ca-certificates; \
    rm -rf /var/lib/apt/lists/*; \
    # o repositorio do dev entra montado, com outro dono: sem isto o git recusa ler ("dubious ownership")
    git config --system --add safe.directory '*'; \
    useradd --create-home --uid 10001 --shell /usr/sbin/nologin depsnitch; \
    mkdir -p /opt/depsnitch /repo /saida /bases /cache; \
    chown depsnitch:depsnitch /opt/depsnitch /saida /bases /cache

USER depsnitch
ENV HOME=/home/depsnitch \
    PATH=/opt/depsnitch/venv/bin:/home/depsnitch/.dotnet/tools:${PATH} \
    PYTHONPATH=/opt/depsnitch \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUTF8=1 \
    DOTNET_CLI_TELEMETRY_OPTOUT=1 \
    DOTNET_NOLOGO=1 \
    DEPSNITCH_NA_IMAGEM=1 \
    DEPSNITCH_BASES=/bases \
    DEPSNITCH_CACHE=/cache \
    DEPSNITCH_IMAGEM=${DEPSNITCH_COMMIT}

COPY --chown=depsnitch:depsnitch requirements.txt /opt/depsnitch/
RUN set -eu; python3 -m venv /opt/depsnitch/venv; \
    pip install --no-cache-dir --disable-pip-version-check -r /opt/depsnitch/requirements.txt; \
    dotnet tool install --global CycloneDX --version "${CYCLONEDX_VERSAO}"; \
    dotnet tool install --global coverlet.console --version "${COVERLET_VERSAO}"

# o extrator ja vai compilado: a corrida nao precisa do NuGet para ele
COPY --chown=depsnitch:depsnitch estrutura/ /opt/depsnitch/estrutura/
RUN dotnet build /opt/depsnitch/estrutura/Depsnitch.Estrutura -c Release --nologo -v q

COPY --chown=depsnitch:depsnitch depsnitch/ /opt/depsnitch/depsnitch/

# /repo: o repositorio a analisar, montado so para leitura. /saida: onde o relatorio e a pasta da corrida ficam.
# /bases: a base de avisos (depsnitch atualizar). /cache: o que o depsnitch guarda entre corridas.
VOLUME ["/saida", "/bases", "/cache"]
WORKDIR /repo
ENTRYPOINT ["python", "-m", "depsnitch"]
CMD ["--help"]
