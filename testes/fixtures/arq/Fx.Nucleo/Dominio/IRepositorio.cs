// Interface generica: quem a implementa com Pedido depende das duas.
namespace Fx.Nucleo.Dominio;

public interface IRepositorio<T> where T : Entidade
{
    void Salvar(T item);
    IReadOnlyList<T> Todos();
}
