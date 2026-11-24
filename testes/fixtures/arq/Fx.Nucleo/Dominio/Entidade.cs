// Classe abstrata com propriedade automatica: conta na abstracao do assembly.
namespace Fx.Nucleo.Dominio;

public abstract class Entidade
{
    public Guid Id { get; } = Guid.NewGuid();
}
