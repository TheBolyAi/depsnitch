# Comportamentos errados congelados de propósito

A Onda 0 congela o que o prumo faz **hoje**, inclusive o que está errado. Cada item abaixo é uma
diferença que uma onda posterior vai produzir **de propósito**. Quando o golden ou um teste mudar,
a mudança tem de estar nesta lista, com a onda que a causou. Nada fora da lista pode mudar.

As notas citadas estão em `prumo-notas-ci-local/` (fora deste repositório).

## Golden `fx-falhas` (harness da Fase 1, em memória)

| caso | hoje | o certo | achado | onda |
|---|---|---|---|---|
| F1 gitleaks, imagem inexistente | `executou`, 0 achados | `falhou`, com motivo | MOD-001 | 1 |
| F2 osv, imagem inexistente | `executou`, 0 | `falhou` | MOD-001 | 1 |
| F3 semgrep, imagem inexistente | `executou`, 0, "0 arquivos lidos" | `falhou` | MOD-001 | 1 |
| F4b osv sem rede | `executou`, 0 (na rede eram 5) | `falhou` | MOD-001 | 1 |
| F4c semgrep sem rede | `executou`, 0, "0 arquivos lidos" | `falhou` | MOD-001 | 1 |
| F5a Roslyn com C# quebrado | `executou`, 0 em 0 regras (o CA5351 some) | `falhou` | MOD-001 | 1 |
| F6b testes em pt-BR | o detalhe "Passed!/Failed!" some (a linha é "Com falha! – ...") | detalhe lido do TRX | POR-004 | 3 |

O F4a (gitleaks sem rede) **acerta** hoje: o gitleaks não precisa de rede. O F5b (testes com build
quebrado) também acerta: é a única etapa que se denuncia.

## Golden `fx-main`

| o quê | hoje | achado | onda |
|---|---|---|---|
| segredo: o detalhe do achado traz "autor fixture" | dado pessoal no HTML (o golden não guarda o detalhe, só o HTML mostra) | SEG-004 / ADR-0008 | 2-3 |
| osv: Newtonsoft (NuGet) não aparece | sem `packages.lock.json` o osv não lê NuGet; só o `dotnet-vulnerable` pega | MOD-002 | 4 |
| semgrep: "N arquivos lidos" conta arquivo que nenhuma regra abriu | a nota de alcance mente para cima | C3 da Fase 1 | 4 |
| semgrep: `eval` em `App.tsx` não é pego | `p/typescript` + `p/react` não têm a regra | (limite da ferramenta, não do prumo) | — |
| sbom: só o NuGet (1 componente); o lodash não entra | não há SBOM npm | ALV-001 | 4 |
| licenças: lista negra por substring | ver `test_funcoes_puras.py` (`CONHECIDO`) | ADR-0011 | 4 |

## Golden `fx-env-vaza`

| o quê | hoje | achado | onda |
|---|---|---|---|
| o build do repositório analisado lê o `PRUMO_GIT_TOKEN` de quem chamou | a gravação registra `token_visivel=24` | SEG-002 a | 1 (critério: `token_visivel=0`, medido em corrida real, não na reprodução) |

## Testes de funções puras (`test_funcoes_puras.py`, marcados `CONHECIDO`)

- `_sev_osv`: todo vetor CVSS vira MÉDIA (o mapa só conhece rótulos).
- `_licenca`: só a 1ª entrada de licença é lida.
- `_licenca_desconhecida`: "Proprietary" cai como desconhecida.
- `_copyleft`: LGPL vira ALTA; "MIT OR GPL" é falso positivo; EUPL, BUSL e Elastic são falso negativo.
- `decodificar`: o BOM sobrevive como `﻿`.
- `_duracao(59.6)` dá "60s".
- `sast_dotnet` com erro de compilação na saída continua `ok` (MOD-001).

## O que ainda não está congelado

- **Golden de repositório real.** O plano previa `agentflow-7bd889f4`. Em 2026-11-11 o AgentFlow saiu
  da responsabilidade do arquiteto, e a amostra real ficou para decidir. Até lá, só a fixture.
  Quando houver amostra: golden **só de contagens** (`extrair(..., modo="contagens")`), nunca
  `arquivo:linha` de segredo; as contagens de osv e semgrep marcadas como voláteis (dependem da base
  online e do registry).
- O pre-push (`ganchos/pre-push`): é shell, fora do seam. O critério dele é da Onda 1 (H1-H3 no Git for Windows).
