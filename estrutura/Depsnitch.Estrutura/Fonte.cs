using System.Security.Cryptography;
using System.Text;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

namespace Depsnitch.Estrutura;

/// <summary>
/// Complexidade ciclomatica de FONTE de um metodo, pela lista do NDepend (ADR-0017).
/// </summary>
/// <remarks>
/// <para>
/// Definicao (ndepend.com/docs/code-metrics, relida em 26/11/2026): 1 + o numero destas expressoes no corpo do
/// metodo: if, while, for, foreach, case, default, continue, goto, &amp;&amp;, ||, catch, operador ternario ?:, ?? e os
/// padroes "and" e "or" do C# 9. Nao contam: else, do, switch, try, using, throw, finally, return, criacao de
/// objeto, chamada de metodo e acesso a campo.
/// </para>
/// <para>
/// So sintaxe: o arquivo e lido como texto e vira uma arvore. Nada de projeto, solution ou referencias, entao nao
/// ha o que "nao carregar". Lambda e funcao local contam no metodo que os contem, como as linhas logicas.
/// </para>
/// <para>
/// O que nao esta na lista do NDepend nao conta, mesmo sendo desvio: o operador ?. e os bracos de uma expressao
/// switch. Seguir a lista e o que torna o numero comparavel.
/// </para>
/// </remarks>
public sealed class Fonte
{
    private sealed record Arquivo(SyntaxNode Raiz, IReadOnlyList<(int Inicio, int Fim, SyntaxNode No)> Membros);

    private readonly Dictionary<string, Arquivo?> _arquivos = new(StringComparer.Ordinal);
    private readonly SortedSet<string> _comErro = new(StringComparer.Ordinal);
    private readonly Dictionary<string, string[]?> _linhas = new(StringComparer.Ordinal);

    /// <summary>Arquivos que nao deu para ler como C#: os metodos deles saem sem complexidade de fonte.</summary>
    public IReadOnlyCollection<string> ComErroDeSintaxe => _comErro;

    /// <summary>Metodos com arquivo e linha no PDB que nao foram achados no fonte.</summary>
    public int SemCasar { get; private set; }

    /// <summary>
    /// Complexidade de fonte do membro declarado em <paramref name="caminho"/> que contem alguma das linhas.
    /// Null se o arquivo nao existe, nao e C#, tem erro de sintaxe, ou se nenhum membro contem as linhas.
    /// </summary>
    /// <param name="linhas">Linhas (a partir de 1) dos pontos de sequencia do metodo, a primeira na frente.</param>
    /// <param name="especie">Do metodo no binario: decide que declaracao procurar no fonte.</param>
    /// <param name="contarFalha">Falso para membro que o compilador escreveu: nao ter declaracao no fonte e o esperado.</param>
    public MedidaDeFonte? Medir(string caminho, IReadOnlyList<int> linhas, EspecieNoFonte especie, bool contarFalha = true)
    {
        if (linhas.Count == 0 || Abrir(caminho) is not { } arquivo)
            return null;

        SyntaxNode? membro = especie switch
        {
            // Instrucoes de nivel superior: o "metodo" e o conjunto das instrucoes soltas do arquivo.
            EspecieNoFonte.Principal => arquivo.Raiz,
            // O primeiro ponto de um construtor costuma ser um inicializador de campo, fora da declaracao dele.
            // Por isso vale qualquer linha do construtor, e so serve uma declaracao de construtor.
            EspecieNoFonte.Construtor => linhas.Select(l => MaisInterno(arquivo, l, so: SyntaxKind.ConstructorDeclaration))
                .FirstOrDefault(n => n is not null),
            _ => MaisInterno(arquivo, linhas[0], so: null),
        };
        if (membro is null)
        {
            // Construtor sem declaracao (implicito ou primario) nao tem o que casar: nao e falha, e nao e contado.
            if (contarFalha && especie != EspecieNoFonte.Construtor)
                SemCasar++;
            return null;
        }
        var corpo = Corpo(membro, especie).ToList();
        return new MedidaDeFonte(1 + corpo.Count(Conta), corpo.Select(n => Profundidade(n, membro)).DefaultIfEmpty(0).Max(),
                                 LinhasDeComentario(membro, especie, arquivo), Forma(membro, especie));
    }

    /// <summary>
    /// A forma do corpo do membro (AB#76): os simbolos dele, com cada nome trocado por "I" e cada valor fixo por "L",
    /// resumidos num hash. Dois metodos com a mesma forma sao copia um do outro, mesmo com nomes e valores trocados.
    /// So o corpo entra: o nome do metodo, os parametros e o tipo de retorno nao. Comentario e espaco nao contam.
    /// </summary>
    private static string Forma(SyntaxNode membro, EspecieNoFonte especie)
    {
        IEnumerable<SyntaxToken> simbolos = especie == EspecieNoFonte.Principal
            ? membro.ChildNodes().OfType<GlobalStatementSyntax>().SelectMany(g => g.DescendantTokens())
            : membro switch
            {
                BaseMethodDeclarationSyntax m => ((SyntaxNode?)m.Body ?? m.ExpressionBody)?.DescendantTokens() ?? [],
                AccessorDeclarationSyntax a => ((SyntaxNode?)a.Body ?? a.ExpressionBody)?.DescendantTokens() ?? [],
                LocalFunctionStatementSyntax f => ((SyntaxNode?)f.Body ?? f.ExpressionBody)?.DescendantTokens() ?? [],
                _ => membro.DescendantTokens(),
            };
        var texto = new StringBuilder();
        foreach (var s in simbolos)
        {
            texto.Append(s.Kind() switch
            {
                SyntaxKind.IdentifierToken => "I",
                SyntaxKind.NumericLiteralToken or SyntaxKind.StringLiteralToken or SyntaxKind.CharacterLiteralToken
                    or SyntaxKind.InterpolatedStringTextToken or SyntaxKind.Utf8StringLiteralToken
                    or SyntaxKind.SingleLineRawStringLiteralToken or SyntaxKind.MultiLineRawStringLiteralToken => "L",
                var outro => ((int)outro).ToString(System.Globalization.CultureInfo.InvariantCulture),
            }).Append(' ');
        }
        return Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(texto.ToString())))[..16].ToLowerInvariant();
    }

    /// <summary>
    /// Quantos comandos de controle (if, laco, switch, try, using, lock) envolvem este no, contando ele, ate o membro.
    /// O "else if" nao aprofunda: e o mesmo nivel do if de cima, como quem le enxerga.
    /// </summary>
    private static int Profundidade(SyntaxNode no, SyntaxNode membro)
    {
        if (!Aninha(no))
            return 0;
        var n = 0;
        for (var atual = no; atual is not null && atual != membro; atual = atual.Parent)
            if (Aninha(atual) && !(atual.IsKind(SyntaxKind.IfStatement) && atual.Parent.IsKind(SyntaxKind.ElseClause)))
                n++;
        return n;
    }

    private static bool Aninha(SyntaxNode no) => no.Kind() switch
    {
        SyntaxKind.IfStatement or SyntaxKind.WhileStatement or SyntaxKind.DoStatement or SyntaxKind.ForStatement
            or SyntaxKind.ForEachStatement or SyntaxKind.ForEachVariableStatement or SyntaxKind.SwitchStatement
            or SyntaxKind.TryStatement or SyntaxKind.UsingStatement or SyntaxKind.LockStatement or SyntaxKind.FixedStatement => true,
        _ => false,
    };

    /// <summary>Linhas distintas do membro com comentario (de linha, de bloco ou de documentacao, a que vem logo antes dele).</summary>
    private static int LinhasDeComentario(SyntaxNode membro, EspecieNoFonte especie, Arquivo arquivo)
    {
        IEnumerable<SyntaxTrivia> trivia = especie == EspecieNoFonte.Principal
            ? membro.ChildNodes().OfType<GlobalStatementSyntax>().SelectMany(g => g.DescendantTrivia(descendIntoTrivia: true))
            : membro.DescendantTrivia(descendIntoTrivia: true);
        var linhas = new HashSet<int>();
        foreach (var t in trivia)
        {
            if (!t.IsKind(SyntaxKind.SingleLineCommentTrivia) && !t.IsKind(SyntaxKind.MultiLineCommentTrivia)
                && !t.IsKind(SyntaxKind.SingleLineDocumentationCommentTrivia) && !t.IsKind(SyntaxKind.MultiLineDocumentationCommentTrivia))
                continue;
            var trecho = t.GetLocation().GetLineSpan();
            for (var l = trecho.StartLinePosition.Line; l <= trecho.EndLinePosition.Line; l++)
                linhas.Add(l);
        }
        return linhas.Count;
    }

    /// <summary>O caractere do arquivo nessa posicao (linha e coluna a partir de 1), ou null se nao da para ler.</summary>
    public char? Caractere(string caminho, int linha, int coluna)
    {
        if (!_linhas.TryGetValue(caminho, out var linhas))
            _linhas[caminho] = linhas = File.Exists(caminho) ? File.ReadAllLines(caminho) : null;
        if (linhas is null || linha < 1 || linha > linhas.Length)
            return null;
        var texto = linhas[linha - 1];
        return coluna >= 1 && coluna <= texto.Length ? texto[coluna - 1] : null;
    }

    /// <summary>Os nos em que se procuram as expressoes: o membro inteiro, ou so as instrucoes soltas do arquivo.</summary>
    private static IEnumerable<SyntaxNode> Corpo(SyntaxNode membro, EspecieNoFonte especie) =>
        especie == EspecieNoFonte.Principal
            ? membro.ChildNodes().OfType<GlobalStatementSyntax>().SelectMany(g => g.DescendantNodes())
            : membro.DescendantNodes();

    /// <summary>A lista do NDepend, item por item.</summary>
    private static bool Conta(SyntaxNode no) => no.Kind() switch
    {
        SyntaxKind.IfStatement => true,                    // if (e cada "else if", que e outro if)
        SyntaxKind.WhileStatement => true,                 // while
        SyntaxKind.ForStatement => true,                   // for
        SyntaxKind.ForEachStatement => true,               // foreach
        SyntaxKind.ForEachVariableStatement => true,       // foreach com desconstrucao
        SyntaxKind.CaseSwitchLabel => true,                // case
        SyntaxKind.CasePatternSwitchLabel => true,         // case com padrao
        SyntaxKind.DefaultSwitchLabel => true,             // default
        SyntaxKind.ContinueStatement => true,              // continue
        SyntaxKind.GotoStatement => true,                  // goto
        SyntaxKind.GotoCaseStatement => true,
        SyntaxKind.GotoDefaultStatement => true,
        SyntaxKind.LogicalAndExpression => true,           // &&
        SyntaxKind.LogicalOrExpression => true,            // ||
        SyntaxKind.CatchClause => true,                    // catch
        SyntaxKind.ConditionalExpression => true,          // ?:
        SyntaxKind.CoalesceExpression => true,             // ??
        SyntaxKind.AndPattern => true,                     // padrao "and" (C# 9)
        SyntaxKind.OrPattern => true,                      // padrao "or" (C# 9)
        _ => false,
    };

    /// <summary>O membro declarado mais interno que contem a linha. Funcao local e lambda nao sao membros.</summary>
    private static SyntaxNode? MaisInterno(Arquivo arquivo, int linha, SyntaxKind? so)
    {
        SyntaxNode? achado = null;
        var menor = int.MaxValue;
        foreach (var (inicio, fim, no) in arquivo.Membros)
        {
            if (linha < inicio || linha > fim || (so is { } especie && !no.IsKind(especie)))
                continue;
            if (fim - inicio < menor)
                (achado, menor) = (no, fim - inicio);
        }
        return achado;
    }

    private static bool Membro(SyntaxNode no) => no switch
    {
        BaseMethodDeclarationSyntax => true,                               // metodo, construtor, destrutor, operador
        AccessorDeclarationSyntax => true,                                 // get, set, init, add, remove
        PropertyDeclarationSyntax p => p.ExpressionBody is not null,       // int X => ...;
        IndexerDeclarationSyntax i => i.ExpressionBody is not null,
        _ => false,
    };

    private Arquivo? Abrir(string caminho)
    {
        if (_arquivos.TryGetValue(caminho, out var pronto))
            return pronto;
        Arquivo? arquivo = null;
        if (caminho.EndsWith(".cs", StringComparison.OrdinalIgnoreCase) && File.Exists(caminho))
        {
            var arvore = CSharpSyntaxTree.ParseText(File.ReadAllText(caminho), new CSharpParseOptions(LanguageVersion.Preview));
            if (arvore.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error))
            {
                _comErro.Add(caminho);
            }
            else
            {
                var raiz = arvore.GetRoot();
                var membros = raiz.DescendantNodes().Where(Membro)
                    .Select(n =>
                    {
                        var span = n.GetLocation().GetLineSpan();
                        return (span.StartLinePosition.Line + 1, span.EndLinePosition.Line + 1, n);
                    })
                    .ToList();
                arquivo = new Arquivo(raiz, membros);
            }
        }
        return _arquivos[caminho] = arquivo;
    }
}

/// <summary>Que declaracao do fonte corresponde a um metodo do binario.</summary>
/// <param name="Complexidade">Ciclomatica, pela lista do NDepend.</param>
/// <param name="Aninhamento">Maior numero de comandos de controle um dentro do outro (0: nenhum).</param>
/// <param name="LinhasDeComentario">Linhas do membro que tem comentario, inclusive o de documentacao logo antes dele.</param>
/// <param name="Forma">A forma do corpo, para achar codigo duplicado (AB#76).</param>
public sealed record MedidaDeFonte(int Complexidade, int Aninhamento, int LinhasDeComentario, string Forma);

public enum EspecieNoFonte
{
    Comum,
    Construtor,
    Principal,
}
