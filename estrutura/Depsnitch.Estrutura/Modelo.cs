namespace Depsnitch.Estrutura;

// O que o extrator grava. So fatos lidos do IL e do PDB; nenhuma metrica derivada.
// Os nomes das propriedades sao o contrato com depsnitch/arquitetura (Python): mudar aqui muda `Esquema`.

/// <summary>Raiz do arquivo.</summary>
public sealed record Documento(
    string Esquema,
    InfoExtrator Extrator,
    IReadOnlyList<Montagem> Assemblies,
    IReadOnlyList<string> NaoCobre,
    IReadOnlyList<string> Avisos);

public sealed record InfoExtrator(string Versao, string Cecil);

/// <summary>Um assembly analisado.</summary>
/// <param name="Arquivo">Caminho relativo a raiz informada, com barra normal.</param>
/// <param name="TemPdb">Sem PDB nao ha arquivo, linha nem pontos de sequencia.</param>
/// <param name="Referencias">Nomes dos assemblies que este referencia (analisados ou nao).</param>
public sealed record Montagem(
    string Nome,
    string Versao,
    string Arquivo,
    bool TemPdb,
    IReadOnlyList<string> Referencias,
    IReadOnlyList<Tipo> Tipos);

/// <summary>Um tipo escrito por alguem. Tipos gerados pelo compilador nao aparecem: sao dobrados no tipo que os declara.</summary>
/// <param name="Nome">Nome completo; tipo aninhado usa <c>+</c>, generico usa <c>`N</c>.</param>
/// <param name="Especie">classe, interface, struct, enum ou delegate.</param>
/// <param name="Abstrato">Interface ou classe abstrata (classe estatica nao conta).</param>
/// <param name="Gerado">Uma ferramenta escreveu o tipo (atributo GeneratedCode, ou declarado dentro de tipo gerado). Fica no modelo, com a marca.</param>
/// <param name="ProfundidadeDeHeranca">Numero de classes base, contando System.Object (classe que so herda de object vale 1). Null: interface, enum, delegate, ou classe base que nao foi achada em disco.</param>
/// <param name="Dependencias">Outros tipos que este usa, de qualquer assembly, com a origem do uso.</param>
public sealed record Tipo(
    string Nome,
    string Namespace,
    string Especie,
    bool Abstrato,
    bool Estatico,
    bool Gerado,
    string Visibilidade,
    string? Base,
    int? ProfundidadeDeHeranca,
    IReadOnlyList<string> Interfaces,
    string? Arquivo,
    int? Linha,
    IReadOnlyList<Campo> Campos,
    IReadOnlyList<Metodo> Metodos,
    IReadOnlyList<Dependencia> Dependencias);

/// <param name="AutoPropriedade">O campo e o que o compilador cria para uma propriedade automatica; `Nome` e o da propriedade.</param>
public sealed record Campo(string Nome, string Tipo, bool Estatico, bool AutoPropriedade);

/// <summary>Um metodo escrito por alguem, com o que o compilador gerou para ele (lambda, async, iterador, funcao local) ja somado.</summary>
/// <param name="Nome">Assinatura: <c>Nome(TipoDoParametro,...)</c>.</param>
/// <param name="Especie">metodo, construtor, acessor (get/set/add/remove) ou operador.</param>
/// <param name="Sintetizado">O compilador escreveu o metodo inteiro: acessor de propriedade automatica e os membros de record (Equals, ToString, copia...).</param>
/// <param name="Instrucoes">Instrucoes IL, do corpo e do codigo gerado para ele.</param>
/// <param name="DesviosIl">Destinos distintos de desvio no IL, so do corpo proprio. A complexidade de IL e 1 + este numero.</param>
/// <param name="PontosDeSequencia">Linhas logicas: pontos de sequencia visiveis do PDB, do corpo e do codigo gerado, sem os das chaves.</param>
/// <param name="ComplexidadeDeFonte">Complexidade ciclomatica contada no fonte, pela lista do NDepend. Null: nao registrada (sem PDB, sem o arquivo, fonte que nao e C#, ou metodo sem declaracao no fonte).</param>
/// <param name="CamposAcessados">Campos de instancia do proprio tipo que o metodo le ou grava.</param>
/// <param name="MetodosChamados">Metodos do proprio tipo que o metodo chama.</param>
/// <param name="Corpo">Impressao digital do IL do metodo (e do codigo gerado para ele): muda quando o corpo muda, nao quando
/// o metodo so muda de linha. Null: metodo sem corpo (abstrato, extern).</param>
/// <param name="Variaveis">Variaveis locais no IL, do corpo proprio (o compilador acrescenta as temporarias dele).</param>
/// <param name="AninhamentoDeFonte">Maior numero de comandos de controle um dentro do outro, no fonte. Null como a complexidade de fonte.</param>
/// <param name="LinhasDeComentario">Linhas com comentario no fonte do metodo. Null como a complexidade de fonte.</param>
/// <param name="ChamadasDeFora">Metodos de outros tipos do produto que o metodo chama, como "Tipo::Assinatura" (AB#75). Os do framework ficam de fora.</param>
/// <param name="FormaDoCorpo">Hash dos simbolos do corpo no fonte, com nomes e valores trocados por marcadores: mesma forma, codigo copiado (AB#76). Null como a complexidade de fonte.</param>
/// <param name="MaquinaDeEstados">O metodo e async ou iterador: o corpo proprio so dispara a maquina de estados que o compilador gerou,
/// e DesviosIl e Variaveis nao medem o codigo escrito (AB#128).</param>
public sealed record Metodo(
    string Nome,
    string Especie,
    bool Estatico,
    bool Abstrato,
    string Visibilidade,
    bool Sintetizado,
    int Parametros,
    int Instrucoes,
    int DesviosIl,
    int? ComplexidadeDeFonte,
    int PontosDeSequencia,
    string? Arquivo,
    int? Linha,
    IReadOnlyList<string> CamposAcessados,
    IReadOnlyList<string> MetodosChamados,
    string? Corpo,
    int Variaveis,
    int? AninhamentoDeFonte,
    int? LinhasDeComentario,
    string? FormaDoCorpo,
    IReadOnlyList<string> ChamadasDeFora,
    bool MaquinaDeEstados);

/// <param name="Tipo">Nome completo do tipo usado.</param>
/// <param name="Assembly">Assembly onde o tipo usado mora.</param>
/// <param name="Origens">Quantas vezes cada forma de uso aparece: heranca, interface, campo, assinatura, atributo, corpo.</param>
public sealed record Dependencia(string Tipo, string Assembly, IReadOnlyDictionary<string, int> Origens);
