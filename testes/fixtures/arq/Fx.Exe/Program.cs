// Instrucoes de nivel superior: nao ha classe declarada. O compilador cria a classe Program e o metodo <Main>$.
// E a raiz de composicao: Saudacao so e usada aqui, e tem de aparecer como usada.
using Fx.Exe;

var registro = new Dictionary<Type, Type> { [typeof(ISaudacao)] = typeof(Saudacao) };
Func<string, string> saudar = nome => new Saudacao().Dizer(nome);   // lambda: codigo gerado dentro de Program
System.Console.WriteLine(saudar("mundo") + registro.Count);
