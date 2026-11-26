// Um servico e a interface dele, usados so pelo Program.cs.
namespace Fx.Exe;

public interface ISaudacao
{
    string Dizer(string nome);
}

public sealed class Saudacao : ISaudacao
{
    public string Dizer(string nome) => "ola, " + nome;
}
