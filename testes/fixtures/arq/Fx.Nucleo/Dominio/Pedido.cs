// Heranca (Entidade), campo (List<Item>, Estado) e corpo de metodo com lambda sem captura.
namespace Fx.Nucleo.Dominio;

public class Pedido : Entidade
{
    private readonly List<Item> _itens = [];
    private Estado _estado = Estado.Aberto;

    public void Adicionar(Item item)
    {
        if (_estado == Estado.Fechado)
            throw new InvalidOperationException("pedido fechado");
        _itens.Add(item);
    }

    public decimal Total() => _itens.Sum(i => i.Preco);

    public void Fechar() => _estado = Estado.Fechado;
}
