#!/usr/bin/env bash
# gerar.sh <pasta de saida>: gera o .deb e o AppImage do app, a partir do ULTIMO COMMIT do repositorio (AB#66).
# Roda dentro da imagem de app/linux/Dockerfile, com o repositorio montado em /src (so leitura):
#
#   docker run --rm -v "<repositorio>:/src:ro" -v "<saida>:/saida" depsnitch-app-linux bash /src/app/linux/gerar.sh /saida
#
# Clona o commit (o que nao esta commitado fica de fora, e a marca da distribuicao sai limpa), prepara os recursos
# (Python portatil, depsnitch e ferramentas de Linux) e chama o build de distribuicao do Tauri.
set -euo pipefail
SAIDA="${1:?pasta de saida}"
git config --global --add safe.directory '*'
rm -rf /w/repo && git clone -q /src /w/repo
cd /w/repo/app
npm ci --no-audit --no-fund
npx tauri build --bundles deb,appimage --config src-tauri/tauri.distribuicao.json
mkdir -p "$SAIDA"
# o Tauri usa o productName ("depsnitch app") no nome do arquivo; a release usa o mesmo nome do instalador do Windows
VERSAO="$(node -p "require('./package.json').version")"
cp src-tauri/target/release/bundle/deb/*.deb "$SAIDA/depsnitch-app_${VERSAO}_amd64.deb"
cp src-tauri/target/release/bundle/appimage/*.AppImage "$SAIDA/depsnitch-app_${VERSAO}_amd64.AppImage"
cd "$SAIDA" && sha256sum "depsnitch-app_${VERSAO}_amd64.deb" "depsnitch-app_${VERSAO}_amd64.AppImage" | tee SHA256SUMS
