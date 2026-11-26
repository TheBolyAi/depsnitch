// Um metodo por item da lista de complexidade ciclomatica do NDepend. O numero no nome do metodo e o
// esperado, contado a mao: 1 + as expressoes da lista que aparecem no corpo.
// Ninguem na fixture usa esta classe, para os numeros dos outros tipos nao mudarem.
namespace Fx.Exe;

public class Complexidade
{
    private readonly List<int> _itens = [];

    public Complexidade(int primeiro)                       // construtor declarado: 1 + if = 2
    {
        if (primeiro > 0)
            _itens.Add(primeiro);
    }

    public int Reto1() => 1;

    public int If2(int x) { if (x > 0) { return 1; } return 0; }

    public int IfElseIf3(int x) { if (x > 0) { return 1; } else if (x < 0) { return -1; } else { return 0; } }

    public int While2(int x) { while (x > 10) { x--; } return x; }

    public int DoNaoConta1(int x) { do { x--; } while (x > 10); return x; }

    public int For2(int n) { var s = 0; for (var i = 0; i < n; i++) { s += i; } return s; }

    public int ForEach2(int[] v) { var s = 0; foreach (var i in v) { s += i; } return s; }

    public int Switch4(int x) { switch (x) { case 1: return 10; case 2: return 20; default: return 0; } }

    public int Continue4(int[] v) { var s = 0; foreach (var i in v) { if (i < 0) { continue; } s += i; } return s; }

    public int Goto3(int x) { inicio: if (x > 10) { x--; goto inicio; } return x; }

    public bool E2(int x, int y) => x > 0 && y > 0;

    public bool Ou3(int x, int y, int z) => x > 0 || y > 0 || z > 0;

    public int Catch3(string s) { try { return int.Parse(s); } catch (FormatException) { return -1; } catch (OverflowException) { return -2; } finally { _itens.Clear(); } }

    public int Ternario2(int x) => x > 0 ? 1 : 2;

    public string Coalesce2(string? s) => s ?? "vazio";

    public int? NuloCondicionalNaoConta1(string? s) => s?.Length;

    public bool Padroes3(int x) => x is > 0 and < 10 or 99;

    public string ExpressaoSwitchNaoConta1(int x) => x switch { 1 => "um", 2 => "dois", _ => "outro" };

    // lambda e funcao local contam no metodo que os contem: 1 + ?: do lambda + if da funcao local = 3
    public int LambdaEFuncaoLocal3(int[] v)
    {
        return v.Select(i => i > 0 ? i : 0).Sum() + Dobro(v.Length);

        int Dobro(int n)
        {
            if (n > 100)
                return 200;
            return n * 2;
        }
    }

    // async: o corpo vira uma maquina de estados no binario, mas no fonte e um metodo comum: 1 + if + && = 3
    public async Task<int> Assincrono3(int x, int y)
    {
        await Task.Yield();
        if (x > 0 && y > 0)
            return 1;
        return 0;
    }

    // sobrecarga: cada uma e achada pela sua linha
    public int Sobrecarga1(int x) => x;

    public int Sobrecarga2(string s) => s.Length > 0 ? 1 : 0;

    // propriedade escrita a mao: o get tem 1 + ?? = 2, o set tem 1 + if = 2
    private string? _nome;

    public string Nome
    {
        get => _nome ?? "sem nome";
        set { if (value.Length > 0) { _nome = value; } }
    }

    public int Total => _itens.Count > 0 ? _itens.Sum() : 0;      // propriedade de expressao: 1 + ?: = 2

    public int Automatica { get; set; }                           // acessor que o compilador escreve: 1
}
