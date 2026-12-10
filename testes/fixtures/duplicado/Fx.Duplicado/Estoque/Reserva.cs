// Codigo duplicado (AB#76): `Prazo` e copia de `Pedidos/Frete.Calcular` com outros nomes e valores. `Parecido` tem uma
// linha a mais e NAO e duplicado: a regra so pega copia exata ou com nomes trocados.
namespace Fx.Duplicado.Estoque;

public sealed class Reserva
{
    public decimal Prazo(decimal quantidade, int dias, bool urgente)
    {
        var resultado = 0m;
        if (quantidade <= 0)
            return 0m;
        if (dias > 30)
            resultado += dias * 1.5m;
        else
            resultado += 7m;
        for (var n = 0; n < 5; n++)
            resultado += quantidade * n;
        if (urgente)
            resultado *= 3;
        resultado = Math.Round(resultado, 1);
        return resultado;
    }

    public decimal Parecido(decimal quantidade, int dias, bool urgente)
    {
        var resultado = 0m;
        if (quantidade <= 0)
            return 0m;
        if (dias > 30)
            resultado += dias * 1.5m;
        else
            resultado += 7m;
        for (var n = 0; n < 5; n++)
            resultado += quantidade * n;
        if (urgente)
            resultado *= 3;
        resultado -= 1m;
        resultado = Math.Round(resultado, 1);
        return resultado;
    }

    public static decimal Arredondar(decimal total) => Math.Round(total, 2);
}
