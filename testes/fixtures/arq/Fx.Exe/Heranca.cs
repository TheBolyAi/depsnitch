// Cadeias de heranca com o valor esperado no nome, contando System.Object (definicao do NDepend).
// A de excecao tem quatro classes base: InvalidOperationException, SystemException, Exception e Object.
// Ninguem na fixture usa estes tipos, para os numeros dos outros nao mudarem.
namespace Fx.Exe;

public class Raiz1
{
}

public class Filha2 : Raiz1
{
}

public sealed class Neta3 : Filha2
{
}

public class ErroDeNegocio4 : InvalidOperationException
{
}

public struct Ponto2
{
    public int X;
}
