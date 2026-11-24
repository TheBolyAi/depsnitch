// Codigo gerado pelo compilador: async (maquina de estados), lambda com captura (closure),
// funcao local e iterador. Nada disso pode aparecer como tipo; tudo conta no metodo de origem.
using Fx.Nucleo.Dominio;

namespace Fx.Nucleo.Servicos;

public class ServicoDePedidos
{
    private readonly IRepositorio<Pedido> _repositorio;
    private int _criados;

    public ServicoDePedidos(IRepositorio<Pedido> repositorio) => _repositorio = repositorio;

    public async Task<Pedido> CriarAsync(IEnumerable<Item> itens, decimal minimo)
    {
        await Task.Yield();
        var pedido = new Pedido();
        foreach (var item in itens.Where(i => i.Preco >= minimo))   // lambda com captura de 'minimo'
            pedido.Adicionar(item);
        Registrar(pedido);
        return pedido;

        void Registrar(Pedido novo)                                 // funcao local que usa campos do tipo
        {
            _repositorio.Salvar(novo);
            _criados++;
        }
    }

    public IEnumerable<Pedido> Caros(decimal acima)                 // iterador
    {
        foreach (var pedido in _repositorio.Todos())
            if (pedido.Total() > acima)
                yield return pedido;
    }

    public int Criados() => _criados;
}
