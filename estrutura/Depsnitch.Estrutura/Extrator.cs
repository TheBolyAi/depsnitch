using Mono.Cecil;
using Mono.Cecil.Cil;

namespace Depsnitch.Estrutura;

/// <summary>
/// Le um assembly e devolve os fatos: tipos, membros e quem usa quem.
/// Nao resolve referencias em disco para montar o grafo: o assembly de destino vem do escopo da referencia.
/// Assim um pacote ausente na pasta nao derruba a leitura nem muda o resultado.
/// </summary>
public sealed class Extrator
{
    public const string Heranca = "heranca";
    public const string Interface = "interface";
    public const string CampoOrigem = "campo";
    public const string Assinatura = "assinatura";
    public const string Atributo = "atributo";
    public const string Corpo = "corpo";

    private readonly string _raiz;
    private readonly IReadOnlyList<string> _pastasDeBusca;
    private readonly SortedSet<string> _avisos = new(StringComparer.Ordinal);
    // Os assemblies do produto (os que estao sendo lidos): chamada a metodo de tipo deles entra em ChamadasDeFora (AB#75).
    private readonly IReadOnlySet<string> _doProduto;

    public Extrator(string raiz, IEnumerable<string> pastasDeBusca, IEnumerable<string>? doProduto = null)
    {
        _raiz = Path.GetFullPath(raiz);
        _pastasDeBusca = pastasDeBusca.Select(Path.GetFullPath).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
        _doProduto = new HashSet<string>(doProduto ?? [], StringComparer.Ordinal);
    }

    private readonly Fonte _fonte = new();

    /// <summary>Os avisos da leitura. Os do fonte entram no fim, ja somados: um por arquivo seria ruido.</summary>
    public IReadOnlyCollection<string> Avisos
    {
        get
        {
            var todos = new SortedSet<string>(_avisos, StringComparer.Ordinal);
            if (_herancaSemResolver > 0)
                todos.Add($"{_herancaSemResolver} tipo(s) com classe base em assembly que nao foi achado em disco; saem sem profundidade de heranca");
            if (_fonte.SemCasar > 0)
                todos.Add($"{_fonte.SemCasar} metodo(s) com arquivo e linha no PDB nao foram achados no fonte; saem sem complexidade de fonte");
            foreach (var arquivo in _fonte.ComErroDeSintaxe)
                todos.Add($"{Relativo(arquivo) ?? Path.GetFileName(arquivo)}: o fonte nao pode ser lido como C#; os metodos dele saem sem complexidade de fonte");
            return todos;
        }
    }

    /// <summary>Le um arquivo. Devolve null, com aviso, se ele nao for um assembly .NET legivel.</summary>
    public Montagem? Ler(string caminho)
    {
        var rel = Relativo(caminho) ?? Path.GetFileName(caminho);
        AssemblyDefinition? asm = null;
        var temPdb = false;
        try
        {
            (asm, temPdb) = Abrir(caminho);
            var tipos = asm.Modules.SelectMany(m => m.Types).SelectMany(ComAninhados)
                .Where(t => !Nomes.TipoGerado(t))
                .Select(t => LerTipo(t, temPdb))
                .OrderBy(t => t.Nome, StringComparer.Ordinal)
                .ToList();
            if (!temPdb)
                _avisos.Add($"{rel}: sem PDB legivel; os tipos saem sem arquivo, linha e pontos de sequencia");
            return new Montagem(
                asm.Name.Name,
                asm.Name.Version?.ToString() ?? "",
                rel,
                temPdb,
                asm.MainModule.AssemblyReferences.Select(r => r.Name).Distinct().OrderBy(n => n, StringComparer.Ordinal).ToList(),
                tipos);
        }
        catch (BadImageFormatException)
        {
            _avisos.Add($"{rel}: nao e um assembly .NET; ignorado");
            return null;
        }
        finally
        {
            asm?.Dispose();
        }
    }

    private (AssemblyDefinition, bool) Abrir(string caminho)
    {
        ReaderParameters Parametros(bool simbolos)
        {
            var resolvedor = new DefaultAssemblyResolver();
            foreach (var pasta in _pastasDeBusca)
                resolvedor.AddSearchDirectory(pasta);
            foreach (var pasta in PastasDoRuntime)      // para seguir a heranca ate System.Object
                resolvedor.AddSearchDirectory(pasta);
            return new ReaderParameters { ReadSymbols = simbolos, InMemory = true, AssemblyResolver = resolvedor };
        }

        if (File.Exists(Path.ChangeExtension(caminho, ".pdb")))
        {
            try
            {
                return (AssemblyDefinition.ReadAssembly(caminho, Parametros(true)), true);
            }
            catch (Exception e) when (e is SymbolsNotFoundException or SymbolsNotMatchingException or InvalidOperationException or NotSupportedException)
            {
                // PDB de outro build, ou em formato que o Cecil nao le: segue sem simbolos, com aviso.
            }
        }
        return (AssemblyDefinition.ReadAssembly(caminho, Parametros(false)), false);
    }

    /// <summary>As pastas do runtime do .NET em que o extrator esta rodando: a biblioteca base e os frameworks vizinhos (ASP.NET).</summary>
    /// <remarks>
    /// So servem para seguir a cadeia de heranca por tipos de fora do produto. E o runtime do extrator, nao o do
    /// produto: se o produto e de uma versao mais antiga, a cadeia lida e a da versao instalada.
    /// </remarks>
    private static readonly IReadOnlyList<string> PastasDoRuntime = AcharPastasDoRuntime();

    private static List<string> AcharPastasDoRuntime()
    {
        var pastas = new List<string>();
        var nucleo = Path.GetDirectoryName(typeof(object).Assembly.Location);
        if (string.IsNullOrEmpty(nucleo) || !Directory.Exists(nucleo))
            return pastas;
        pastas.Add(nucleo);
        var versao = Path.GetFileName(nucleo);
        var compartilhado = Path.GetDirectoryName(Path.GetDirectoryName(nucleo));
        if (compartilhado is null || !Directory.Exists(compartilhado))
            return pastas;
        foreach (var framework in Directory.GetDirectories(compartilhado).OrderBy(p => p, StringComparer.Ordinal))
        {
            // A mesma versao do nucleo, se houver; senao a mais nova instalada desse framework.
            var mesma = Path.Combine(framework, versao);
            var escolhida = Directory.Exists(mesma) ? mesma
                : Directory.GetDirectories(framework).OrderBy(p => p, StringComparer.Ordinal).LastOrDefault();
            if (escolhida is not null && !pastas.Contains(escolhida))
                pastas.Add(escolhida);
        }
        return pastas;
    }

    private int _herancaSemResolver;

    /// <summary>Numero de classes base, contando System.Object (definicao de DIT do NDepend). Null se nao se aplica ou nao deu para seguir.</summary>
    private int? ProfundidadeDeHeranca(TypeDefinition tipo)
    {
        if (tipo.IsInterface || tipo.IsEnum || tipo.BaseType is null || tipo.BaseType.FullName == "System.MulticastDelegate")
            return null;
        var profundidade = 0;
        for (var atual = tipo.BaseType; atual is not null;)
        {
            profundidade++;
            if (atual.FullName == "System.Object")
                return profundidade;
            TypeDefinition? definicao;
            try
            {
                definicao = atual.Resolve();
            }
            catch (AssemblyResolutionException)
            {
                definicao = null;
            }
            if (definicao is null)
            {
                _herancaSemResolver++;      // a classe base mora num assembly que nao esta em disco
                return null;
            }
            atual = definicao.BaseType;
        }
        return profundidade;
    }

    private static IEnumerable<TypeDefinition> ComAninhados(TypeDefinition tipo) =>
        new[] { tipo }.Concat(tipo.NestedTypes.SelectMany(ComAninhados));

    // ------------------------------------------------------------------ tipo

    private Tipo LerTipo(TypeDefinition tipo, bool temPdb)
    {
        // Tudo o que o compilador gerou para este tipo (closures, maquinas de estado) e lido como parte dele.
        var gerados = tipo.NestedTypes.SelectMany(ComAninhados)
            .Where(g => Nomes.TipoGerado(g) && ReferenceEquals(Nomes.Dono(g), tipo))
            .ToList();
        var usos = new Usos(tipo);

        usos.Registrar(tipo.BaseType, Heranca);
        foreach (var i in tipo.Interfaces)
            usos.Registrar(i.InterfaceType, Interface);
        foreach (var p in tipo.GenericParameters)
            foreach (var r in p.Constraints)
                usos.Registrar(r.ConstraintType, Assinatura);
        RegistrarAtributos(usos, tipo);
        foreach (var p in tipo.Properties)
            RegistrarAtributos(usos, p);
        foreach (var e in tipo.Events)
            RegistrarAtributos(usos, e);

        foreach (var campo in tipo.Fields)
        {
            usos.Registrar(campo.FieldType, CampoOrigem);
            RegistrarAtributos(usos, campo);
        }
        foreach (var metodo in tipo.Methods)
        {
            var declarado = !Nomes.MetodoGerado(metodo);
            RegistrarAssinatura(usos, metodo, declarado ? Assinatura : Corpo);
            if (declarado)
                RegistrarAtributos(usos, metodo);
            RegistrarCorpo(usos, metodo);
        }
        foreach (var g in gerados)
        {
            foreach (var campo in g.Fields)            // variavel capturada por lambda: e uso dentro de corpo
                usos.Registrar(campo.FieldType, Corpo);
            foreach (var metodo in g.Methods)
            {
                RegistrarAssinatura(usos, metodo, Corpo);
                RegistrarCorpo(usos, metodo);
            }
        }

        var metodos = LerMetodos(tipo, gerados);
        // O arquivo do tipo e o do primeiro metodo, olhando antes os arquivos que alguem escreveu: num tipo parcial com
        // [GeneratedRegex], a outra parte fica em obj/.../RegexGenerator.g.cs, numa linha menor (AB#87).
        var primeiro = metodos.Where(m => m.Arquivo is not null)
            .OrderBy(m => ArquivoGerado(m.Arquivo!)).ThenBy(m => m.Linha).FirstOrDefault();

        return new Tipo(
            Nomes.Completo(tipo),
            NamespaceDe(tipo),
            Especie(tipo),
            tipo.IsInterface || (tipo.IsAbstract && !tipo.IsSealed),
            tipo.IsAbstract && tipo.IsSealed,
            Nomes.GeradoPorFerramenta(tipo),
            Visibilidade(tipo),
            tipo.BaseType is null ? null : Nomes.Completo(SemArgumentos(tipo.BaseType)),
            ProfundidadeDeHeranca(tipo),
            tipo.Interfaces.Select(i => Nomes.Completo(SemArgumentos(i.InterfaceType))).Distinct().OrderBy(n => n, StringComparer.Ordinal).ToList(),
            temPdb ? primeiro?.Arquivo : null,
            temPdb ? primeiro?.Linha : null,
            tipo.Fields.Where(c => !c.IsRuntimeSpecialName)   // value__ do enum
                .Where(c => !c.Name.StartsWith('<') || Nomes.PropriedadeDoCampo(c.Name) is not null)
                .Select(c => new Campo(Nomes.PropriedadeDoCampo(c.Name) ?? c.Name, Nomes.Completo(c.FieldType), c.IsStatic, Nomes.PropriedadeDoCampo(c.Name) is not null))
                .OrderBy(c => c.Nome, StringComparer.Ordinal).ToList(),
            metodos,
            usos.Listar());
    }

    private static TypeReference SemArgumentos(TypeReference tipo) =>
        tipo is GenericInstanceType g ? g.ElementType : tipo;

    private static string NamespaceDe(TypeDefinition tipo)
    {
        while (tipo.DeclaringType is not null)
            tipo = tipo.DeclaringType;
        return tipo.Namespace ?? "";
    }

    private static string Especie(TypeDefinition tipo) =>
        tipo.IsInterface ? "interface"
        : tipo.IsEnum ? "enum"
        : tipo.BaseType?.FullName == "System.MulticastDelegate" ? "delegate"
        : tipo.IsValueType ? "struct"
        : "classe";

    private static string Visibilidade(TypeDefinition t) =>
        t.IsPublic || t.IsNestedPublic ? "public"
        : t.IsNestedFamily ? "protected"
        : t.IsNestedFamilyOrAssembly ? "protected internal"
        : t.IsNestedFamilyAndAssembly ? "private protected"
        : t.IsNestedPrivate ? "private"
        : "internal";

    private static string Visibilidade(MethodDefinition m) =>
        m.IsPublic ? "public"
        : m.IsFamily ? "protected"
        : m.IsFamilyOrAssembly ? "protected internal"
        : m.IsFamilyAndAssembly ? "private protected"
        : m.IsAssembly ? "internal"
        : "private";

    // ------------------------------------------------------------------ usos (dependencias)

    private void RegistrarAtributos(Usos usos, ICustomAttributeProvider membro)
    {
        if (!membro.HasCustomAttributes)
            return;
        foreach (var atributo in membro.CustomAttributes)
        {
            usos.Registrar(atributo.AttributeType, Atributo);
            try
            {
                // typeof(X) passado ao atributo. Ler os argumentos pode exigir abrir outro assembly (enum):
                // se ele nao estiver na pasta, o tipo do atributo ja foi contado e o argumento fica de fora.
                foreach (var argumento in atributo.ConstructorArguments)
                    if (argumento.Value is TypeReference t)
                        usos.Registrar(t, Atributo);
            }
            catch (Exception e) when (e is AssemblyResolutionException or NotSupportedException or InvalidOperationException)
            {
                _avisos.Add("argumentos de atributo nao lidos em pelo menos um membro (assembly de um enum ausente na pasta)");
            }
        }
    }

    private static void RegistrarAssinatura(Usos usos, MethodDefinition metodo, string origem)
    {
        usos.Registrar(metodo.ReturnType, origem);
        foreach (var p in metodo.Parameters)
            usos.Registrar(p.ParameterType, origem);
        foreach (var g in metodo.GenericParameters)
            foreach (var r in g.Constraints)
                usos.Registrar(r.ConstraintType, origem);
    }

    private static void RegistrarCorpo(Usos usos, MethodDefinition metodo)
    {
        if (!metodo.HasBody)
            return;
        foreach (var variavel in metodo.Body.Variables)
            usos.Registrar(variavel.VariableType, Corpo);
        foreach (var tratador in metodo.Body.ExceptionHandlers)
            usos.Registrar(tratador.CatchType, Corpo);
        foreach (var instrucao in metodo.Body.Instructions)
        {
            switch (instrucao.Operand)
            {
                case TypeReference t:
                    usos.Registrar(t, Corpo);
                    break;
                case FieldReference c:
                    usos.Registrar(c.DeclaringType, Corpo);
                    usos.Registrar(c.FieldType, Corpo);
                    break;
                case MethodReference m:
                    usos.Registrar(m.DeclaringType, Corpo);
                    if (m is GenericInstanceMethod g)
                        foreach (var argumento in g.GenericArguments)
                            usos.Registrar(argumento, Corpo);
                    break;
            }
        }
    }

    /// <summary>Acumula os tipos usados por um tipo, ja sem o que o compilador gerou e sem o proprio tipo.</summary>
    private sealed class Usos(TypeDefinition dono)
    {
        private readonly SortedDictionary<(string Tipo, string Assembly), SortedDictionary<string, int>> _mapa = new();

        public void Registrar(TypeReference? referencia, string origem)
        {
            switch (referencia)
            {
                case null or GenericParameter:
                    return;
                case GenericInstanceType g:
                    Registrar(g.ElementType, origem);
                    foreach (var argumento in g.GenericArguments)
                        Registrar(argumento, origem);
                    return;
                case FunctionPointerType f:
                    Registrar(f.ReturnType, origem);
                    foreach (var p in f.Parameters)
                        Registrar(p.ParameterType, origem);
                    return;
                case TypeSpecification e:                    // array, ref, ponteiro, modificador
                    Registrar(e.ElementType, origem);
                    return;
            }

            var alvo = referencia;
            if (referencia is TypeDefinition definicao)
            {
                var escrito = Nomes.Dono(definicao);       // referencia a closure ou maquina de estados: vale o tipo que a contem
                if (escrito is null || ReferenceEquals(escrito, dono))
                    return;
                alvo = escrito;
            }
            else if (referencia.Name.StartsWith('<'))
            {
                return;                                     // tipo gerado de outro assembly: nao e dependencia de ninguem
            }

            var chave = (Nomes.Completo(alvo), Nomes.AssemblyDe(alvo));
            if (!_mapa.TryGetValue(chave, out var origens))
                _mapa[chave] = origens = new SortedDictionary<string, int>(StringComparer.Ordinal);
            origens[origem] = origens.GetValueOrDefault(origem) + 1;
        }

        public IReadOnlyList<Dependencia> Listar() =>
            _mapa.OrderBy(p => p.Key.Tipo, StringComparer.Ordinal).ThenBy(p => p.Key.Assembly, StringComparer.Ordinal)
                .Select(p => new Dependencia(p.Key.Tipo, p.Key.Assembly, p.Value)).ToList();
    }

    // ------------------------------------------------------------------ metodos

    private List<Metodo> LerMetodos(TypeDefinition tipo, List<TypeDefinition> gerados)
    {
        // Corpos que o compilador gerou, agrupados pelo nome do metodo escrito a que pertencem.
        var geradosPorDono = new Dictionary<string, List<MethodDefinition>>(StringComparer.Ordinal);
        // A ordem em que cada corpo foi lido: a impressao do corpo depende dela, e ela nao pode mudar so porque a maquina
        // de estados passou a ser ligada pelo atributo.
        var ordem = new Dictionary<MethodDefinition, int>();
        var orfaos = 0;
        void Dobrar(MethodDefinition corpo, string? dono)
        {
            if (!corpo.HasBody)
                return;
            ordem[corpo] = ordem.Count;
            if (dono is null)
            {
                orfaos++;
                return;
            }
            if (!geradosPorDono.TryGetValue(dono, out var lista))
                geradosPorDono[dono] = lista = [];
            lista.Add(corpo);
        }

        // A maquina de estados de um metodo async ou iterador e de UM metodo: o atributo dele diz qual. Pelo nome, duas
        // sobrecargas async com o mesmo nome levavam as duas maquinas, e saiam com a mesma linha e o mesmo corpo (AB#76).
        var maquinaDe = new Dictionary<TypeDefinition, MethodDefinition>();
        foreach (var m in tipo.Methods)
            foreach (var a in m.CustomAttributes.Where(a => a.AttributeType.Name is "AsyncStateMachineAttribute"
                         or "IteratorStateMachineAttribute" or "AsyncIteratorStateMachineAttribute"))
                if (a.ConstructorArguments.Count == 1 && a.ConstructorArguments[0].Value is TypeReference r && r.Resolve() is { } maquina)
                    maquinaDe[maquina] = m;
        var daMaquina = new Dictionary<MethodDefinition, List<MethodDefinition>>();

        foreach (var m in tipo.Methods.Where(Nomes.MetodoGerado))
            Dobrar(m, Nomes.DonoPeloNome(m.Name));
        foreach (var g in gerados)
        {
            if (MaquinaNaCadeia(g, tipo, maquinaDe) is { } dono)
            {
                if (!daMaquina.TryGetValue(dono, out var lista))
                    daMaquina[dono] = lista = [];
                foreach (var m in g.Methods.Where(m => m.HasBody))    // como antes: o construtor da maquina conta no metodo
                {
                    ordem[m] = ordem.Count;
                    lista.Add(m);
                }
                continue;
            }
            var donoDoTipo = DonoPelaCadeia(g, tipo);
            // O construtor de uma closure ou maquina de estados nao e codigo de ninguem: nao entra em metodo nenhum.
            foreach (var m in g.Methods.Where(m => !m.IsConstructor || donoDoTipo is not null))
                Dobrar(m, donoDoTipo ?? Nomes.DonoPeloNome(m.Name));
        }
        if (orfaos > 0)
            _avisos.Add($"{Nomes.Completo(tipo)}: {orfaos} corpo(s) gerado(s) pelo compilador sem metodo de origem identificado; contam nas dependencias do tipo, nao em metodo");

        // O codigo gerado guarda o nome do metodo de origem sem os sinais: o lambda de "<Main>$" se chama
        // "<<Main>$>b__0_0", e o dono lido dali e "Main". Por isso a segunda busca, pelo nome sem os sinais.
        List<MethodDefinition> GeradosDe(MethodDefinition m) =>
            [.. (daMaquina.GetValueOrDefault(m) ?? [])
                .Concat(geradosPorDono.GetValueOrDefault(m.Name)
                        ?? (Nomes.DonoPeloNome(m.Name) is { } semSinais ? geradosPorDono.GetValueOrDefault(semSinais) : null)
                        ?? [])
                .OrderBy(c => ordem[c])];

        var camposDeInstancia = tipo.Fields.Where(c => !c.IsStatic)
            .ToDictionary(c => c.Name, c => Nomes.PropriedadeDoCampo(c.Name) ?? c.Name, StringComparer.Ordinal);

        return tipo.Methods.Where(m => !Nomes.MetodoGerado(m))
            .Select(m => LerMetodo(tipo, m, GeradosDe(m), camposDeInstancia))
            .OrderBy(m => m.Nome, StringComparer.Ordinal)
            .ToList();
    }

    /// <summary>O metodo dono da maquina de estados que e `gerado` ou que contem `gerado`, ou null.</summary>
    /// <summary>Async ou iterador: o compilador marca o metodo com o atributo que aponta a maquina de estados (AB#128).</summary>
    private static bool TemMaquinaDeEstados(MethodDefinition metodo) =>
        metodo.CustomAttributes.Any(a => a.AttributeType.Name is "AsyncStateMachineAttribute"
            or "IteratorStateMachineAttribute" or "AsyncIteratorStateMachineAttribute");

    private static MethodDefinition? MaquinaNaCadeia(TypeDefinition gerado, TypeDefinition tipo, Dictionary<TypeDefinition, MethodDefinition> maquinaDe)
    {
        for (var atual = gerado; atual is not null && !ReferenceEquals(atual, tipo); atual = atual.DeclaringType)
            if (maquinaDe.TryGetValue(atual, out var dono))
                return dono;
        return null;
    }

    /// <summary>Nome do metodo de origem, olhando o tipo gerado e os tipos gerados que o contem.</summary>
    private static string? DonoPelaCadeia(TypeDefinition gerado, TypeDefinition tipo)
    {
        for (var atual = gerado; atual is not null && !ReferenceEquals(atual, tipo); atual = atual.DeclaringType)
            if (Nomes.DonoPeloNome(atual.Name) is { } dono)
                return dono;
        return null;
    }

    private Metodo LerMetodo(TypeDefinition tipo, MethodDefinition metodo, List<MethodDefinition> gerados, Dictionary<string, string> camposDeInstancia)
    {
        var corpos = new[] { metodo }.Concat(gerados).Where(c => c.HasBody).ToList();
        var campos = new SortedSet<string>(StringComparer.Ordinal);
        var chamados = new SortedSet<string>(StringComparer.Ordinal);
        var deFora = new SortedSet<string>(StringComparer.Ordinal);
        var propria = Nomes.Assinatura(metodo);

        foreach (var instrucao in corpos.SelectMany(c => c.Body.Instructions))
        {
            switch (instrucao.Operand)
            {
                case FieldReference c when DoTipo(c.DeclaringType, tipo) && camposDeInstancia.TryGetValue(c.Name, out var nome):
                    campos.Add(nome);
                    break;
                case MethodReference m when DoTipo(m.DeclaringType, tipo) && !m.Name.StartsWith('<'):
                    var assinatura = Nomes.Assinatura(m is GenericInstanceMethod g ? g.ElementMethod : m);
                    if (assinatura != propria)
                        chamados.Add(assinatura);
                    break;
                // Metodo de outro tipo do produto (AB#75): "Tipo::Assinatura". O do framework fica de fora.
                case MethodReference outro when !outro.Name.StartsWith('<') && _doProduto.Contains(Nomes.AssemblyDe(outro.DeclaringType)):
                    var dono = Nomes.Completo(SemArgumentos(outro.DeclaringType));
                    if (!dono.Contains('<'))
                        deFora.Add(dono + "::" + Nomes.Assinatura(outro is GenericInstanceMethod go ? go.ElementMethod : outro));
                    break;
            }
        }

        var pontos = corpos.SelectMany(c => c.DebugInformation.SequencePoints).Where(p => !p.IsHidden).ToList();
        var inicio = pontos.OrderBy(p => p.StartLine).FirstOrDefault();
        var linhasLogicas = pontos.Count(p => !PontoDeChave(p));
        // O primeiro ponto do corpo proprio da a linha da declaracao; metodo async ou iterador so tem pontos no gerado.
        var proprio = metodo.HasBody ? metodo.DebugInformation.SequencePoints.FirstOrDefault(p => !p.IsHidden) : null;
        var local = proprio ?? inicio;
        var fonte = MedidaDoFonte(metodo, local, pontos);

        return new Metodo(
            propria,
            EspecieDe(metodo),
            metodo.IsStatic,
            metodo.IsAbstract,
            Visibilidade(metodo),
            Nomes.TemAtributoDeGerado(metodo),
            metodo.Parameters.Count,
            corpos.Sum(c => c.Body.Instructions.Count),
            metodo.HasBody ? DesviosDistintos(metodo.Body) : 0,
            fonte?.Complexidade,
            linhasLogicas,
            local is null ? null : Relativo(local.Document.Url),
            local?.StartLine,
            campos.ToList(),
            chamados.ToList(),
            corpos.Count == 0 ? null : ImpressaoDoCorpo(corpos),
            metodo.HasBody ? metodo.Body.Variables.Count : 0,
            fonte?.Aninhamento,
            fonte?.LinhasDeComentario,
            fonte?.Forma,
            deFora.ToList(),
            TemMaquinaDeEstados(metodo));
    }

    // O compilador numera o que gera (`<Fechar>b__3_0`, `<>c__DisplayClass3_0`, `<Abrir>d__5`, `<Fechar>g__Local|3_1`) pela posicao do metodo
    // no tipo: um metodo novo antes dele renumera tudo. O numero sai da impressao para ela nao mudar sem o corpo mudar.
    private static readonly System.Text.RegularExpressions.Regex NumeroDoCompilador =
        new(@"(__|d__|DisplayClass|\|)\d+(_\d+)?", System.Text.RegularExpressions.RegexOptions.CultureInvariant);

    // Tipo local de arquivo (`file class`, que geradores como o de [GeneratedRegex] escrevem) leva no nome um hash do
    // CAMINHO do arquivo: `<RegexGenerator_g>F3A9...__Utilities`. A mesma fonte compilada em outra pasta muda o nome.
    private static readonly System.Text.RegularExpressions.Regex TipoLocalDeArquivo =
        new(@"F[0-9A-Fa-f]{16,}__", System.Text.RegularExpressions.RegexOptions.CultureInvariant);

    private static string Normalizar(string nome) => TipoLocalDeArquivo.Replace(NumeroDoCompilador.Replace(nome, "$1#"), "F#__");

    /// <summary>
    /// SHA-256 (16 primeiros hexadecimais) do IL dos corpos: opcode e operando por extenso, desvio pela posicao da
    /// instrucao de destino. Nao entra nada que mude sem o codigo mudar: deslocamento, token de metadado, linha do PDB.
    /// </summary>
    private static string ImpressaoDoCorpo(List<MethodDefinition> corpos)
    {
        var texto = new System.Text.StringBuilder();
        foreach (var corpo in corpos)
        {
            var instrucoes = corpo.Body.Instructions;
            var posicao = new Dictionary<Instruction, int>();
            for (var i = 0; i < instrucoes.Count; i++)
                posicao[instrucoes[i]] = i;
            texto.Append('#').Append(Normalizar(corpo.Name)).Append('\n');
            foreach (var instrucao in instrucoes)
            {
                texto.Append(instrucao.OpCode.Name).Append(' ');
                texto.Append(instrucao.Operand switch
                {
                    null => "",
                    Instruction alvo => "@" + posicao.GetValueOrDefault(alvo, -1),
                    Instruction[] alvos => string.Join(",", alvos.Select(a => "@" + posicao.GetValueOrDefault(a, -1))),
                    MemberReference membro => Normalizar(membro.FullName),
                    VariableDefinition variavel => "v" + variavel.Index,
                    ParameterDefinition parametro => "p" + parametro.Index,
                    string literal => "\"" + literal + "\"",
                    IFormattable numero => numero.ToString(null, System.Globalization.CultureInfo.InvariantCulture),
                    var outro => outro.ToString() ?? "",
                }).Append('\n');
            }
        }
        var hash = System.Security.Cryptography.SHA256.HashData(System.Text.Encoding.UTF8.GetBytes(texto.ToString()));
        return Convert.ToHexString(hash, 0, 8).ToLowerInvariant();
    }

    /// <summary>Complexidade de fonte do metodo, achando a declaracao dele pelo arquivo e pela linha do PDB (ADR-0017).</summary>
    private MedidaDeFonte? MedidaDoFonte(MethodDefinition metodo, SequencePoint? local, List<SequencePoint> pontos)
    {
        if (local is null || NoDisco(local.Document.Url) is not { } caminho)
            return null;
        var especie = metodo.Name == "<Main>$" ? EspecieNoFonte.Principal
            : metodo.IsConstructor ? EspecieNoFonte.Construtor
            : EspecieNoFonte.Comum;
        // A linha do proprio metodo na frente; depois as outras do mesmo arquivo, em ordem (o construtor precisa).
        var linhas = new[] { local.StartLine }
            .Concat(pontos.Where(p => p.Document.Url == local.Document.Url).Select(p => p.StartLine).OrderBy(l => l))
            .Distinct().ToList();
        return _fonte.Medir(caminho, linhas, especie, contarFalha: !Nomes.TemAtributoDeGerado(metodo));
    }

    /// <summary>Onde o arquivo-fonte esta agora. O build deterministico grava "/_/" no lugar da raiz.</summary>
    private string? NoDisco(string url)
    {
        if (string.IsNullOrEmpty(url))
            return null;
        var caminho = url.StartsWith("/_/", StringComparison.Ordinal) ? Path.Combine(_raiz, url[3..]) : url;
        return File.Exists(caminho) ? caminho : null;
    }

    /// <summary>O ponto de sequencia de uma chave, "{" ou "}". Nao e linha de codigo.</summary>
    /// <remarks>
    /// Definicao de linha logica do NDepend: "sequence points which correspond to C# braces open and close
    /// '{' and '}' are not taken account". O PDB nao diz o que cada ponto e. A chave e um ponto que comeca e
    /// termina na mesma linha com um caractere de largura, mas nao e o unico: o corpo de "int Um() => 1;"
    /// tambem tem um caractere. Por isso o caractere e conferido no arquivo-fonte. Sem o arquivo no disco, vale
    /// so a largura, e um membro de expressao de um caractere fica com uma linha a menos.
    /// </remarks>
    private bool PontoDeChave(SequencePoint ponto)
    {
        if (ponto.StartLine != ponto.EndLine || ponto.EndColumn - ponto.StartColumn != 1)
            return false;
        if (NoDisco(ponto.Document.Url) is not { } caminho || _fonte.Caractere(caminho, ponto.StartLine, ponto.StartColumn) is not { } c)
            return true;
        return c is '{' or '}';
    }

    private static bool DoTipo(TypeReference referencia, TypeDefinition tipo) =>
        ReferenceEquals(SemArgumentos(referencia), tipo) || SemArgumentos(referencia).FullName == tipo.FullName;

    private static string EspecieDe(MethodDefinition m) =>
        m.IsConstructor ? "construtor"
        : m.IsGetter || m.IsSetter || m.IsAddOn || m.IsRemoveOn ? "acessor"
        : m.IsSpecialName && m.Name.StartsWith("op_", StringComparison.Ordinal) ? "operador"
        : "metodo";

    /// <summary>Destinos distintos de desvio: a complexidade ciclomatica de IL e 1 + este numero.</summary>
    private static int DesviosDistintos(MethodBody corpo)
    {
        var destinos = new HashSet<int>();
        foreach (var instrucao in corpo.Instructions)
        {
            if (instrucao.Operand is Instruction um)
                destinos.Add(um.Offset);
            else if (instrucao.Operand is Instruction[] varios)
                foreach (var d in varios)
                    destinos.Add(d.Offset);
        }
        return destinos.Count;
    }

    // ------------------------------------------------------------------ caminhos

    /// <summary>Caminho relativo a raiz, com barra normal. Null se o arquivo estiver fora dela: caminho absoluto nao sai no JSON.</summary>
    /// <summary>Arquivo que um gerador de fonte escreveu no build: fica em obj/ ou termina em .g.cs.</summary>
    internal static bool ArquivoGerado(string relativo) =>
        relativo.StartsWith("obj/", StringComparison.Ordinal) || relativo.Contains("/obj/", StringComparison.Ordinal)
        || relativo.EndsWith(".g.cs", StringComparison.OrdinalIgnoreCase) || relativo.EndsWith(".g.i.cs", StringComparison.OrdinalIgnoreCase);

    private string? Relativo(string caminho)
    {
        if (string.IsNullOrEmpty(caminho))
            return null;
        if (caminho.StartsWith("/_/", StringComparison.Ordinal))   // build deterministico (ContinuousIntegrationBuild)
            return caminho[3..];
        string completo;
        try
        {
            completo = Path.GetFullPath(caminho);
        }
        catch (Exception e) when (e is ArgumentException or NotSupportedException or PathTooLongException)
        {
            return null;
        }
        var rel = Path.GetRelativePath(_raiz, completo);
        if (Path.IsPathRooted(rel) || rel.StartsWith("..", StringComparison.Ordinal))
        {
            _avisos.Add("ha arquivo-fonte fora da raiz informada (codigo gerado ou pacote com fonte embutido); sai sem caminho");
            return null;
        }
        return rel.Replace('\\', '/');
    }
}
