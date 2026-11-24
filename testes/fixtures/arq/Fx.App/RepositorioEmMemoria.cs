// Implementa a interface do outro assembly: dependencia entre assemblies por interface.
using Fx.Nucleo.Dominio;

namespace Fx.App;

public sealed class RepositorioEmMemoria : IRepositorio<Pedido>
{
    private readonly List<Pedido> _pedidos = [];

    public void Salvar(Pedido item) => _pedidos.Add(item);

    public IReadOnlyList<Pedido> Todos() => _pedidos;
}
