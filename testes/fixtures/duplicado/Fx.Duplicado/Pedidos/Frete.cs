// Codigo duplicado (AB#76): `Calcular` tem a mesma forma de `Estoque/Reserva.Prazo`, com os nomes e os valores trocados.
// `Arredondar` tambem e igual a um metodo de la, mas e curto demais (menos de 10 linhas logicas) para contar.
namespace Fx.Duplicado.Pedidos;

public static class Frete
{
    public static decimal Calcular(decimal peso, int distancia, bool expresso)
    {
        var total = 0m;
        if (peso <= 0)
            return 0m;
        if (distancia > 100)
            total += distancia * 0.5m;
        else
            total += 10m;
        for (var i = 0; i < 3; i++)
            total += peso * i;
        if (expresso)
            total *= 2;
        total = Math.Round(total, 2);
        return total;
    }

    public static decimal Arredondar(decimal valor) => Math.Round(valor, 2);
}
