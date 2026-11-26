// Codigo que uma ferramenta escreveu, como um cliente de servico gerado: a classe tem o atributo GeneratedCode.
// A classe de dentro nao tem o atributo, mas esta declarada dentro de uma que tem: tambem e gerada.
// Ninguem na fixture usa as duas, para os numeros dos outros tipos nao mudarem.
using System.CodeDom.Compiler;

namespace Fx.Exe;

[GeneratedCode("ferramenta-de-exemplo", "1.0")]
public class ClienteGerado
{
    public Resposta Chamar() => new Resposta();

    public class Resposta
    {
        public int Codigo() => 200;
    }
}
