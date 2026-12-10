// Duas sobrecargas async com o mesmo nome (AB#76). Cada uma tem a sua maquina de estados; o extrator liga cada maquina
// ao metodo pelo atributo, e nao pelo nome. Antes, as duas saiam com a linha e o corpo das duas juntas, e viravam
// "duplicado" de si mesmas.
namespace Fx.Duplicado.Pedidos;

public sealed class Aviso
{
    private readonly List<string> _enviados = [];

    public async Task<int> Enviar(string texto, CancellationToken ct)
    {
        await Task.Delay(1, ct);
        if (string.IsNullOrWhiteSpace(texto))
            return 0;
        _enviados.Add(texto.Trim());
        return _enviados.Count;
    }

    public async Task<int> Enviar(CancellationToken ct)
    {
        var total = 0;
        foreach (var texto in _enviados)
        {
            await Task.Delay(1, ct);
            if (texto.Length > 10)
                total++;
        }
        return total;
    }
}
