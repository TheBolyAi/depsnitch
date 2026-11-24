// Os dois metodos usam os dois campos: um grupo de coesao so. LCOM = 1 - 4/(3x2) = 0,333 (o construtor conta em M).
namespace Fx.Nucleo.Coesao;

public class Coesa
{
    private int _a;
    private int _b;

    public int Soma() => _a + _b;

    public void Trocar() => (_a, _b) = (_b, _a);
}
