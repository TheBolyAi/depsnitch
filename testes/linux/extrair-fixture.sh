#!/bin/sh
# Compila a fixture de arquitetura e o extrator do depsnitch DENTRO de um conteiner Linux e roda o extrator.
#
#   /src    o repositorio do depsnitch, montado somente para leitura
#   /saida  pasta onde o estrutura.json e gravado
#
# Quem chama e testes/test_linux.py, que compara o resultado, byte a byte, com o gravado no Windows.
set -e
cp -r /src/estrutura /tmp/estrutura
cp -r /src/testes/fixtures/arq /tmp/arq
find /tmp/estrutura /tmp/arq -type d \( -name bin -o -name obj \) -prune -exec rm -rf {} +
cd /tmp/arq
dotnet build Fx.sln --nologo -v q
dotnet build /tmp/estrutura/Depsnitch.Estrutura --nologo -v q -c Release -o /tmp/extrator
dotnet /tmp/extrator/depsnitch-estrutura.dll --raiz /tmp/arq --saida /saida/estrutura.json \
  /tmp/arq/Fx.Nucleo/bin/Debug/net8.0/Fx.Nucleo.dll \
  /tmp/arq/Fx.App/bin/Debug/net8.0/Fx.App.dll \
  /tmp/arq/Fx.Exe/bin/Debug/net8.0/Fx.Exe.dll
