// Tipo parcial com [GeneratedRegex] (AB#87). O gerador de fonte escreve a outra parte em
// obj/.../RegexGenerator.g.cs, e o metodo gerado fica numa linha MENOR que a do primeiro metodo deste arquivo.
// O arquivo do tipo tem de ser este, nao o gerado: e aqui que alguem vai mexer.
//
// As linhas abaixo empurram o codigo para depois da linha do metodo gerado.
//
//
//
//
//
//
//
//
//
//
//
//
//
//
//
//
//
//
//
//
//
using System.Text.RegularExpressions;

namespace Fx.Gerador;

public static partial class Formatos
{
    public static bool CepValido(string texto) => Cep().IsMatch(texto);

    [GeneratedRegex("^[0-9]{5}-[0-9]{3}$")]
    private static partial Regex Cep();
}
