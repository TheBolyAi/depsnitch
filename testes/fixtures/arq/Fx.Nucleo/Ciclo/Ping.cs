// Ciclo de proposito: Fx.Nucleo.Ciclo.Ida usa Fx.Nucleo.Ciclo.Volta e vice-versa.
using Fx.Nucleo.Ciclo.Volta;

namespace Fx.Nucleo.Ciclo.Ida;

public class Ping
{
    public Pong Responder() => new Pong();
}
