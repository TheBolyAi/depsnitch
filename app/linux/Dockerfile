# syntax=docker/dockerfile:1
#
# O ambiente que gera o app de desktop para Linux (AB#66): o SDK do .NET (para compilar o extrator), o Rust, o Node,
# o Python e as bibliotecas do WebKitGTK que o Tauri pede. Usado por app/linux/gerar.sh; serve igual para um CI.
#
#   docker build -t depsnitch-app-linux app/linux
#
# Imagem de base por digest, como a imagem do depsnitch (imagem/Dockerfile).
FROM mcr.microsoft.com/dotnet/sdk:10.0@sha256:046c6df62a10abcd536338aeefa0aba0faa63d028f35250e50ef62feb2a034db

RUN set -eu; apt-get update; \
    apt-get install -y --no-install-recommends \
      build-essential pkg-config curl file patchelf git python3 python3-venv nodejs npm \
      libwebkit2gtk-4.1-dev libssl-dev librsvg2-dev libayatana-appindicator3-dev libxdo-dev; \
    rm -rf /var/lib/apt/lists/*

# Rust estavel, perfil minimo, so para o usuario do build
ENV RUSTUP_HOME=/opt/rustup CARGO_HOME=/opt/cargo PATH=/opt/cargo/bin:$PATH
RUN curl -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain stable --no-modify-path \
    && rustc --version
# o linuxdeploy do AppImage roda sem FUSE dentro do conteiner
ENV APPIMAGE_EXTRACT_AND_RUN=1
WORKDIR /w
