# Fixture de arquitetura

Solution mínima, escrita para o extrator `estrutura/` ter um grafo que cabe na cabeça. Cada arquivo
existe por um motivo, dito no comentário do topo. O grafo esperado está escrito à mão em
`testes/test_estrutura_fixture.py`; se você mudar um arquivo daqui, mude o teste antes.

Não tem dependência de pacote: compila só com o SDK, sem rede.

| pasta | o que exercita |
|---|---|
| `Fx.Nucleo/Dominio` | herança, interface genérica, record, enum, propriedade automática |
| `Fx.Nucleo/Servicos` | código gerado pelo compilador: lambda, `async`, iterador, função local |
| `Fx.Nucleo/Ciclo` | ciclo entre dois namespaces |
| `Fx.Nucleo/Coesao` | uma classe coesa e uma sem coesão, para o LCOM |
| `Fx.App` | dependência entre assemblies |
| `Fx.Exe` | executável com instruções de nível superior: a classe `Program` que o compilador cria, com lambda. Não referencia os outros dois. Tem também um tipo gerado por ferramenta (`[GeneratedCode]`) com um tipo aninhado |

Depois de mudar a fixture, regrave a estrutura esperada:

```powershell
.venv\Scripts\python -m testes.gravar_estrutura
```
