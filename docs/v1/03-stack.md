# 3. Stack da V1

Definido em 24/11/2026. Tudo é software livre, sem licença a pagar.

## Dentro da imagem

| Peça | Para quê | Versão | Licença |
|---|---|---|---|
| SDK do .NET | build, testes e analisadores do compilador | **10** (LTS, suporte até 14/11/2028) | MIT |
| Runtimes do .NET 6, 7, 8 e 9 | rodar os testes de produtos que ainda estão nessas versões | a última de cada uma | MIT |
| Python | o orquestrador do depsnitch | o do sistema da imagem (3.12 em 02/12/2026) | PSF |
| gitleaks | segredos no histórico do git | 8.30.1 | MIT |
| osv-scanner | dependências vulneráveis, com base local | 1.9.1 | Apache-2.0 |
| CycloneDX .NET | SBOM e licenças | 5.5.0 | Apache-2.0 |
| Extrator de estrutura | dependências e métricas de arquitetura | do próprio depsnitch, com Mono.Cecil 0.11.6 | MIT (Cecil) |

As versões são as que o depsnitch usa hoje. Como cada peça é fixada na imagem: gitleaks e osv-scanner, por versão e SHA-256; SDK e runtimes, pelo digest da imagem de base; o CycloneDX, por versão; o Python é o do sistema da imagem.

## Em volta da imagem

| Onde | Peça | Para quê | Licença |
|---|---|---|---|
| Máquina do dev | Docker Engine no WSL2, ou Podman | rodar a imagem. **Não** exige Docker Desktop | Apache-2.0 |
| Máquina do dev | lançador do depsnitch (script) | montar o código e chamar a imagem | a do depsnitch |
| Kubernetes | GitLab Runner, executor Kubernetes | receber o job e subir o pod | MIT |
| Kubernetes | Helm chart `gitlab-runner` | instalar e atualizar o runner | MIT |
| Os dois | registro de imagens | guardar a imagem do depsnitch | — |
| Os dois | volume `depsnitch-bases` | base de vulnerabilidades | — |

## Por que o SDK 10, e não o 11

O .NET 11 saiu em 10/11/2026, com suporte até a mesma data do 10. A V1 fica no 10 por quatro motivos:

1. Os analisadores vêm com o SDK. Trocar o SDK muda os números do relatório, e eles deixam de bater com o que o dev vê.
2. Produto que fixa o SDK 10 no `global.json` não compila só com o 11.
3. O depsnitch é Python; o extrator em C# não precisa de recurso novo da linguagem.
4. O 11.0.100 é a primeira versão do SDK.

**Como o 11 entra depois:** a versão do SDK é um parâmetro único da imagem. Quando o primeiro produto migrar, sobe-se o SDK, mede-se a diferença nos números e registra-se.

## Produtos em .NET fora de suporte

O 6, o 7, o 8 e o 9 já saíram de suporte (o 8 e o 9 em 10/11/2026). O SDK 10 compila esses projetos, mas rodar os testes exige o runtime da versão.

Decisão de 24/11: **a imagem leva esses runtimes.** Sem eles, o G1 de um produto antigo nunca passaria. O relatório avisa quando o produto está numa versão sem suporte.

## Regras para a stack

- Só entra na imagem ferramenta com licença permissiva (MIT, Apache-2.0, BSD, MPL-2.0).
- Ferramenta GPL ou LGPL só como programa separado, nunca ligada ao código do depsnitch.
- Ferramenta que não é software livre fica fora (SonarAnalyzer, CodeQL, InspectCode).
- Subir a versão de uma ferramenta é uma mudança com teste: os resultados da fixture têm de ser conferidos.

## O que ficou de fora, e por quê

| Ferramenta | Motivo |
|---|---|
| semgrep | a V1 é só .NET, e a versão gratuita não lê C# moderno. Desde 08/12/2026 o front é lido pelo Opengrep ([`../sast.md`](../sast.md)) |
| Trivy, KICS | imagem e infraestrutura como código não estão no escopo da V1 |
| SonarQube | não tem visão de arquitetura, e os analisadores não são software livre |

## Em aberto

- **Versão do osv-scanner.** A 1.9.1 é de 2024 e há versões mais novas. Subir é decisão separada, com medição. (O gitleaks subiu para a 8.30.1 em 01/12/2026.)
- **Python da imagem.** A imagem usa o Python do sistema dela (3.12), e o depsnitch é desenvolvido no 3.13. A suíte do depsnitch ainda não passa inteira no Linux, por causa de testes gravados no Windows (AB#10970).
