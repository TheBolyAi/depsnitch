// Dois grupos que nao se falam: UsaA so toca _a, UsaB so toca _b. LCOM = 1 - 2/(3x2) = 0,667; e a classe a dividir.
namespace Fx.Nucleo.Coesao;

public class SemCoesao
{
    private int _a;
    private int _b;

    public int UsaA() => _a++;

    public int UsaB() => _b++;
}
