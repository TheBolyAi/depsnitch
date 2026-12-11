using System.Reflection;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Serialization;
using Depsnitch.Estrutura;

// depsnitch-estrutura: le assemblies .NET ja compilados e grava a estrutura deles em JSON (ADR-0016).
//
//   depsnitch-estrutura --raiz <pasta do repositorio> --saida <arquivo.json> <a.dll> <b.dll> ...
//   depsnitch-estrutura --raiz <pasta> --saida <arquivo.json> --lista <arquivo com um caminho por linha>
//
// Codigos de saida: 0 leu ao menos um assembly e gravou; 2 uso errado; 3 nenhum assembly legivel.
// A mesma entrada gera sempre o mesmo arquivo, byte a byte: tudo sai ordenado e sem data.

const int Ok = 0, UsoErrado = 2, NadaLido = 3;

string? raiz = null, saida = null;
var arquivos = new List<string>();
for (var i = 0; i < args.Length; i++)
{
    switch (args[i])
    {
        case "--raiz" when i + 1 < args.Length:
            raiz = args[++i];
            break;
        case "--saida" when i + 1 < args.Length:
            saida = args[++i];
            break;
        case "--lista" when i + 1 < args.Length:
            arquivos.AddRange(File.ReadAllLines(args[++i]).Select(l => l.Trim()).Where(l => l.Length > 0));
            break;
        case "--versao":
            Console.WriteLine(VersaoDoExtrator());
            return Ok;
        default:
            if (args[i].StartsWith("--", StringComparison.Ordinal))
                return Uso($"opcao desconhecida ou sem valor: {args[i]}");
            arquivos.Add(args[i]);
            break;
    }
}
if (raiz is null || saida is null || arquivos.Count == 0)
    return Uso("faltou --raiz, --saida ou a lista de assemblies");

var ausentes = arquivos.Where(a => !File.Exists(a)).ToList();
if (ausentes.Count > 0)
    return Uso("arquivo inexistente: " + string.Join("; ", ausentes));

// Ordem e duplicatas da linha de comando nao podem mudar o resultado.
arquivos = arquivos.Select(Path.GetFullPath).Distinct(StringComparer.OrdinalIgnoreCase).OrderBy(a => a, StringComparer.OrdinalIgnoreCase).ToList();
var extrator = new Extrator(raiz, arquivos.Select(a => Path.GetDirectoryName(a)!), arquivos.Select(NomeDoAssembly));
var lidos = arquivos.Select(extrator.Ler).OfType<Montagem>().OrderBy(m => m.Nome, StringComparer.Ordinal).ThenBy(m => m.Arquivo, StringComparer.Ordinal).ToList();

if (lidos.Count == 0)
{
    Console.Error.WriteLine("depsnitch-estrutura: nenhum assembly .NET legivel entre os arquivos informados");
    foreach (var aviso in extrator.Avisos)
        Console.Error.WriteLine("  " + aviso);
    return NadaLido;
}

var documento = new Documento(
    "depsnitch-estrutura/1",
    new InfoExtrator(VersaoDoExtrator(), typeof(Mono.Cecil.AssemblyDefinition).Assembly.GetName().Version?.ToString() ?? ""),
    lidos,
    [
        "uso de nameof(X) e de constante de outro tipo: o compilador troca pelo valor e nao sobra referencia no IL",
        "tipo declarado com 'file' (C# 11): o nome gerado pelo compilador faz ele ser tratado como codigo gerado",
        "lambda ou funcao local em metodo com sobrecarga: o codigo gerado e somado a todas as sobrecargas de mesmo nome",
        "chamada por interface ou metodo virtual: a ligacao entre metodos vai para o metodo declarado (a interface ou a base), nao para a implementacao que roda",
        "chamada por reflexao, dynamic ou injecao de dependencia configurada por texto",
        "complexidade de fonte de codigo que nao e C#, de construtor sem declaracao (implicito ou primario) e de membro que o compilador escreveu",
    ],
    extrator.Avisos.ToList());

var opcoes = new JsonSerializerOptions
{
    WriteIndented = true,
    PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
    DefaultIgnoreCondition = JsonIgnoreCondition.Never,
    Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
};
var json = JsonSerializer.Serialize(documento, opcoes).ReplaceLineEndings("\n") + "\n";
Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(saida))!);
File.WriteAllText(saida, json, new System.Text.UTF8Encoding(encoderShouldEmitUTF8Identifier: false));

// Linha unica e fixa: quem chama confere estes numeros contra o JSON (prova de leitura).
Console.WriteLine($"depsnitch-estrutura: {lidos.Count} assemblies, {lidos.Sum(m => m.Tipos.Count)} tipos, " +
                  $"{lidos.Sum(m => m.Tipos.Sum(t => t.Dependencias.Count))} dependencias, {extrator.Avisos.Count} avisos");
return Ok;

static int Uso(string motivo)
{
    Console.Error.WriteLine($"depsnitch-estrutura: {motivo}");
    Console.Error.WriteLine("uso: depsnitch-estrutura --raiz <pasta> --saida <arquivo.json> [--lista <arquivo>] <assembly.dll>...");
    return UsoErrado;
}

static string VersaoDoExtrator() =>
    Assembly.GetExecutingAssembly().GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion.Split('+')[0] ?? "0";

// O nome do assembly de um arquivo, para saber o que e do produto (AB#75). Arquivo que nao e assembly: o nome do arquivo.
static string NomeDoAssembly(string caminho)
{
    try
    {
        return AssemblyName.GetAssemblyName(caminho).Name ?? Path.GetFileNameWithoutExtension(caminho);
    }
    catch (Exception e) when (e is BadImageFormatException or FileLoadException or IOException)
    {
        return Path.GetFileNameWithoutExtension(caminho);
    }
}
