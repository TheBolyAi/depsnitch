# Fixture de código duplicado

Um projeto só, para a regra de código duplicado (AB#76). Fica separado da fixture `arq` para não mudar as contagens e a
nota de dívida de que os testes dela dependem.

| arquivo | o que exercita |
|---|---|
| `Fx.Duplicado/Pedidos/Frete.cs` | `Calcular`: cópia de `Reserva.Prazo` com nomes e valores trocados; `Arredondar`: cópia curta, que não conta |
| `Fx.Duplicado/Estoque/Reserva.cs` | `Prazo`: a cópia; `Parecido`: uma linha a mais, que não é duplicado |

Depois de mudar a fixture, regrave a estrutura esperada:

```powershell
.venv\Scripts\python -m testes.gravar_estrutura duplicado
```
