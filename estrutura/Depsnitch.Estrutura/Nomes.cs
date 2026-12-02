using System.Text.RegularExpressions;
using Mono.Cecil;

namespace Depsnitch.Estrutura;

/// <summary>
/// Nomes e a regra que separa o que alguem escreveu do que o compilador gerou.
/// E a parte mais sensivel do extrator: um erro aqui distorce acoplamento e coesao sem dar sinal (ADR-0016).
/// </summary>
public static partial class Nomes
{
    // "<Metodo>d__5" (maquina de estados), "<Metodo>b__0" (lambda), "<Metodo>g__Local|0_0" (funcao local),
    // "<<Metodo>g__Local|0_0>b__1" (lambda dentro de funcao local): o dono e o primeiro nome entre os sinais.
    [GeneratedRegex(@"^<+([^<>]+)>")]
    private static partial Regex DonoDoGerado();

    // "<Main>$" (instrucoes de nivel superior) e "<Clone>$" (record) sao metodos de verdade com nome especial.
    [GeneratedRegex(@"^<\w+>\$$")]
    private static partial Regex NomeEspecial();

    public static bool TemAtributoDeGerado(ICustomAttributeProvider membro) =>
        membro.HasCustomAttributes && membro.CustomAttributes.Any(a =>
            a.AttributeType.FullName == "System.Runtime.CompilerServices.CompilerGeneratedAttribute");

    /// <summary>Tipo que uma ferramenta escreveu, e nao uma pessoa: cliente de servico gerado, saida de gerador de fonte.</summary>
    /// <remarks>
    /// Vale para o tipo com o atributo GeneratedCode, para o que esta declarado dentro dele, e para o que esta
    /// declarado dentro de um tipo criado pelo compilador (a saida do GeneratedRegex fica assim).
    /// O tipo continua no modelo: outros dependem dele. A marca serve para ele nao entrar em lista nem em regra.
    /// </remarks>
    public static bool GeradoPorFerramenta(TypeDefinition tipo)
    {
        for (var atual = tipo; atual is not null; atual = atual.DeclaringType)
        {
            if (atual.HasCustomAttributes && atual.CustomAttributes.Any(a =>
                    a.AttributeType.FullName == "System.CodeDom.Compiler.GeneratedCodeAttribute"))
                return true;
            if (!ReferenceEquals(atual, tipo) && TipoGerado(atual))
                return true;
        }
        return false;
    }

    /// <summary>Tipo criado pelo compilador: closure, maquina de estados, tipo anonimo, atributo embutido.</summary>
    /// <remarks>O Program de instrucoes de nivel superior tem a marca de gerado, mas e codigo que alguem escreveu.</remarks>
    public static bool TipoGerado(TypeDefinition tipo) =>
        !ProgramaDeNivelSuperior(tipo)
        && (tipo.Name.StartsWith('<') || tipo.Name.Contains("<>") || TemAtributoDeGerado(tipo)
            || tipo.Name == "<Module>");

    /// <summary>A classe que o compilador cria para um Program.cs sem classe declarada.</summary>
    /// <remarks>
    /// As instrucoes viram o corpo do metodo "&lt;Main&gt;$". E a raiz de composicao do executavel: se ficar
    /// de fora, tudo o que so e usado ali aparece como se ninguem dependesse dele.
    /// </remarks>
    public static bool ProgramaDeNivelSuperior(TypeDefinition tipo) =>
        !tipo.Name.StartsWith('<') && tipo.HasMethods && tipo.Methods.Any(m => m.Name == "<Main>$");

    /// <summary>Metodo criado pelo compilador DENTRO de um tipo escrito por alguem: lambda sem captura e funcao local.</summary>
    /// <remarks>Acessor de propriedade automatica tem o atributo, mas e membro declarado: nao conta como gerado.</remarks>
    public static bool MetodoGerado(MethodDefinition metodo) =>
        metodo.Name.StartsWith('<') && !NomeEspecial().IsMatch(metodo.Name);

    /// <summary>Nome do metodo escrito por alguem a que um nome gerado pertence, ou null se o nome nao diz.</summary>
    public static string? DonoPeloNome(string nomeGerado)
    {
        var m = DonoDoGerado().Match(nomeGerado);
        return m.Success ? m.Groups[1].Value : null;
    }

    /// <summary>Campo de apoio de propriedade automatica: "&lt;Nome&gt;k__BackingField" devolve "Nome".</summary>
    public static string? PropriedadeDoCampo(string nomeDoCampo) =>
        nomeDoCampo.EndsWith(">k__BackingField", StringComparison.Ordinal) ? DonoPeloNome(nomeDoCampo) : null;

    /// <summary>O tipo escrito por alguem que contem este: ele mesmo, ou o primeiro ancestral nao gerado.</summary>
    public static TypeDefinition? Dono(TypeDefinition tipo)
    {
        var atual = tipo;
        while (atual is not null && TipoGerado(atual))
            atual = atual.DeclaringType;
        return atual;
    }

    /// <summary>Nome completo estavel: "Espaco.Externo+Interno`1".</summary>
    public static string Completo(TypeReference tipo) => tipo.FullName.Replace('/', '+');

    /// <summary>Assinatura estavel de metodo: "Nome(Tipo1,Tipo2)".</summary>
    public static string Assinatura(MethodReference metodo) =>
        $"{metodo.Name}({string.Join(",", metodo.Parameters.Select(p => Completo(p.ParameterType)))})";

    /// <summary>Assembly onde um tipo referenciado mora, pelo escopo da referencia. Nao resolve nada em disco.</summary>
    public static string AssemblyDe(TypeReference tipo) => tipo.Scope switch
    {
        AssemblyNameReference r => r.Name,
        ModuleDefinition m => m.Assembly.Name.Name,
        ModuleReference m => m.Name,
        _ => "?",
    };
}
