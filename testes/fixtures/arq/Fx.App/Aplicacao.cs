// Classe estatica (abstract + sealed no IL): nao pode contar como tipo abstrato.
using Fx.Nucleo.Dominio;
using Fx.Nucleo.Servicos;

namespace Fx.App;

public static class Aplicacao
{
    public static async Task<decimal> RodarAsync()
    {
        var servico = new ServicoDePedidos(new RepositorioEmMemoria());
        var pedido = await servico.CriarAsync([new Item("caneta", 3m), new Item("caderno", 20m)], 5m);
        return pedido.Total();
    }
}
