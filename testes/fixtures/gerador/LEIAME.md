# Fixture de gerador de fonte

Um projeto só, com código que um gerador de fonte completa no build (`[GeneratedRegex]`). Fica separado da fixture
`arq` de propósito: os tipos que o gerador escreve mudariam as contagens e a nota de dívida de que os testes da `arq`
dependem.

| arquivo | o que exercita |
|---|---|
| `Fx.Gerador/Formatos.cs` | tipo parcial cuja outra parte o gerador escreve em `obj/`, numa linha menor: o arquivo do tipo tem de ser o escrito (AB#87) |

Depois de mudar a fixture, regrave a estrutura esperada:

```powershell
.venv\Scripts\python -m testes.gravar_estrutura gerador
```
