"""A aba Arquitetura do relatorio: o que os desenhos tem de mostrar, conferido no HTML gerado da fixture."""
from __future__ import annotations

import json
import re
from pathlib import Path

from depsnitch import relatorio as R
from depsnitch import relatorio_arquitetura as RA
from depsnitch.arquitetura import analise, grafo

ESTRUTURA = json.loads((Path(__file__).parent / "fixtures" / "arq" / "estrutura.json").read_text(encoding="utf-8"))
DOC = analise.analisar(ESTRUTURA)
HTML = RA.secao(DOC)
IDA, VOLTA = "Fx.Nucleo.Ciclo.Ida", "Fx.Nucleo.Ciclo.Volta"


def test_sem_documento_a_aba_fica_vazia():
    assert RA.secao(None) == "" and RA.secao({}) == ""


# ------------------------------------------------------------------ ordem e camadas (grafo)
def test_ordem_de_dependencia_poe_quem_e_usado_antes_e_o_ciclo_junto():
    usa = {n["nome"]: set(n["usa"]) for n in DOC["namespaces"]}
    ordem = grafo.ordem_de_dependencia(usa)
    pos = {n: i for i, n in enumerate(ordem)}
    assert sorted(ordem) == sorted(usa)
    assert pos["Fx.Nucleo.Dominio"] < pos["Fx.Nucleo.Servicos"] < pos["Fx.App"]
    assert abs(pos[IDA] - pos[VOLTA]) == 1


def test_camadas_dao_lugar_a_todo_no_inclusive_aos_do_ciclo():
    c = grafo.camadas({n["nome"]: set(n["usa"]) for n in DOC["namespaces"]})
    assert (c["Fx.Nucleo.Dominio"], c["Fx.Nucleo.Servicos"], c["Fx.App"]) == (0, 1, 2)
    assert c[IDA] == c[VOLTA] and c["Fx.Nucleo.Coesao"] == 0


# ------------------------------------------------------------------ matriz
def test_matriz_tem_uma_linha_por_namespace_e_marca_o_ciclo():
    m = RA.matriz_de_dependencia(DOC["namespaces"], DOC["dependencias"]["namespaces"])
    assert m.count("<tr><th scope='row'") == 8
    assert m.count("class='arq-tras'") == 1                 # so UMA dependencia para tras: o ciclo Ida/Volta
    assert "↺1" in m and "parte de um ciclo" in m
    assert m.count("↺ ciclo</span>") == 2                    # as duas linhas do ciclo ganham o selo
    assert "Fx.App usa 4 tipo(s) de Fx.Nucleo.Dominio" in m


def test_matriz_sem_ciclo_nao_tem_celula_para_tras():
    sem_ciclo = [n for n in DOC["namespaces"] if n["nome"] not in (IDA, VOLTA)]
    deps = [d for d in DOC["dependencias"]["namespaces"] if d["de"] not in (IDA, VOLTA)]
    m = RA.matriz_de_dependencia(sem_ciclo, deps)
    assert "class='arq-tras'" not in m and "↺ ciclo</span>" not in m


# ------------------------------------------------------------------ abstracao por instabilidade
def test_grafico_tem_um_ponto_por_pacote_com_instabilidade_e_destaca_a_zona_da_dor():
    g = RA.grafico_abstracao_instabilidade(DOC["assemblies"], "Assemblies")
    assert g.count("<circle") == 2                          # Fx.Exe nao usa nem e usado: fica sem ponto
    assert g.count("class='arq-ponto arq-erro'") == 1        # Fx.Nucleo: concreto e so usado
    assert "Fx.Nucleo: 10 tipos, instabilidade 0,00, abstração 0,20, distância 0,80 (zona da dor)" in g
    # quem nao usa nem e usado no produto nao tem instabilidade: fica fora do desenho, e isso e dito
    ns = RA.grafico_abstracao_instabilidade(DOC["namespaces"], "Namespaces")
    assert ns.count("<circle") == 7 and "1 sem ponto" in ns   # entram o namespace global e o Fx.Exe


def test_tabela_traz_os_mesmos_numeros_do_grafico():
    t = RA.tabela_de_pacotes(DOC["assemblies"], "assemblies")
    assert "Tabela: 3 assemblies" in t and "zona da dor" in t
    assert re.search(r"Fx\.Nucleo</td><td class='num'>10</td><td class='num'>2</td><td class='num'>0</td>"
                     r"<td class='num'>0,00</td><td class='num'>0,20</td><td class='num'>0,80</td>", t)
    # "nao se aplica" aparece como travessao, nunca como zero
    assert "—" in RA.tabela_de_pacotes(DOC["namespaces"], "namespaces")


# ------------------------------------------------------------------ grafo
def test_grafo_tem_um_bloco_por_pacote_e_uma_linha_por_dependencia():
    g = RA.grafo_de_dependencia(DOC["namespaces"], DOC["dependencias"]["namespaces"])
    # 8 namespaces, um deles sem ligacao com os outros: ele sai do desenho e vira texto
    assert g.count("<g class='arq-no") == 7 and g.count("<path class='arq-aresta") == 6
    assert "Sem ligação com os outros, e por isso fora do desenho: Fx.Nucleo.Coesao." in g
    assert g.count("<path class='arq-aresta arq-erro'") == 2            # ida e volta do ciclo
    assert g.count("class='arq-no arq-erro'") == 2
    assert "data-de='Fx.App' data-para='Fx.Nucleo.Servicos'" in g


# ------------------------------------------------------------------ grafo legivel com muitos projetos (AB#10918)
def _pacote(nome, usa=(), usado_por=(), tipos=5):
    return {"nome": nome, "tipos": tipos, "usa": list(usa), "usadoPor": list(usado_por), "zonaNoProduto": "equilibrio",
            "instabilidadeNoProduto": 0.5, "abstracao": 0.2, "distanciaNoProduto": 0.3}


def _produto(ligacoes, soltos=()):
    """Pacotes e dependencias a partir de uma lista de (de, para)."""
    nomes = sorted({n for par in ligacoes for n in par} | set(soltos))
    pacotes = [_pacote(n, [b for a, b in ligacoes if a == n], [a for a, b in ligacoes if b == n]) for n in nomes]
    return pacotes, [{"de": a, "para": b, "tipos": 1 + i} for i, (a, b) in enumerate(ligacoes)]


EM_CAMADAS = [("Api", "Aplicacao"), ("Aplicacao", "Dominio"), ("Api", "Dominio"), ("Infra", "Dominio"), ("Api", "Infra")]


def test_atalho_e_a_ligacao_que_tem_outro_caminho():
    """Api usa Dominio, mas ja chega la por Aplicacao (e por Infra): e atalho. As outras quatro nao tem outro caminho."""
    usa = {"Api": {"Aplicacao", "Dominio", "Infra"}, "Aplicacao": {"Dominio"}, "Infra": {"Dominio"}, "Dominio": set()}
    assert RA.atalhos(usa, lambda a, b: False) == {("Api", "Dominio")}


def test_ligacao_dentro_de_um_ciclo_nunca_e_atalho():
    usa = {"A": {"B", "C"}, "B": {"C"}, "C": {"A"}}
    assert RA.atalhos(usa, lambda a, b: True) == set()                  # os tres estao no mesmo ciclo
    assert ("A", "C") in RA.atalhos(usa, lambda a, b: False)            # sem a protecao, A -> C seria atalho


def test_no_desenho_o_atalho_fica_marcado_e_as_ligacoes_diretas_nao():
    g = RA.grafo_de_dependencia(*_produto(EM_CAMADAS))
    assert g.count("<path class='arq-aresta") == 5 and g.count("<path class='arq-aresta arq-atalho'") == 1
    assert "class='arq-aresta arq-atalho'" in g.split("data-de='Api' data-para='Dominio'")[0].rsplit("<path", 1)[1]
    assert "mostrar também os 1 atalho(s)" in g and "<b>1 ligação(ões) são só atalho</b>" in g
    assert "atalho: também chega lá por outro caminho" in g


def test_sem_atalho_nao_ha_a_opcao_de_mostrar():
    g = RA.grafo_de_dependencia(*_produto([("Api", "Aplicacao"), ("Aplicacao", "Dominio")]))
    assert "arq-atalho" not in g and "arq-grafo-todas" not in g and "são só atalho" not in g


def test_sem_script_os_atalhos_aparecem_o_css_so_esconde_com_script():
    assert ".js .arq-grafo:not(.todas):not(.foco) .arq-atalho{display:none}" in RA.CSS
    assert ".arq-atalho{display:none}" not in RA.CSS.replace(".js .arq-grafo:not(.todas):not(.foco) .arq-atalho{display:none}", "")\
        .replace(".arq-grafo.foco .arq-atalho:not(.liga){display:none}", "")


def test_cada_bloco_tem_a_ficha_com_o_que_usa_e_quem_o_usa():
    g = RA.grafo_de_dependencia(*_produto(EM_CAMADAS))
    assert g.count("<div class='arq-ficha' data-ficha=") == 4 and g.count("class='arq-ficha' data-ficha='Api' hidden") == 1
    ficha = g.split("data-ficha='Dominio'")[1].split("<div class='arq-ficha'")[0]
    assert "<h4>Usa (0)</h4><ul><li class='vazio'>ninguém</li></ul>" in ficha and "<h4>É usado por (3)</h4>" in ficha
    # quem mais usa vem primeiro: Infra (4 tipos), depois Api (3), depois Aplicacao (2)
    assert ficha.index("Infra</span>") < ficha.index("Api</span>") < ficha.index("Aplicacao</span>")
    assert "<b>5</b> tipos" in ficha and "de instabilidade" in ficha


def test_bloco_em_ciclo_tem_o_selo_na_ficha():
    g = RA.grafo_de_dependencia(*_produto([("A", "B"), ("B", "A"), ("C", "A")]))
    assert "↺ em ciclo" in g.split("data-ficha='A'")[1].split("<div class='arq-ficha'")[0]
    assert "↺ em ciclo" not in g.split("data-ficha='C'")[1]


def test_quem_nao_tem_ligacao_sai_do_desenho_e_e_citado():
    g = RA.grafo_de_dependencia(*_produto([("Api", "Dominio")], soltos=["Utilitarios", "Ferramentas"]))
    assert g.count("<g class='arq-no") == 2
    assert "fora do desenho: Ferramentas, Utilitarios." in g
    assert "data-ficha='Utilitarios'" not in g


def test_grafo_sem_ligacao_nenhuma_desenha_todos():
    """Se ninguem usa ninguem, nao ha "os outros": os blocos ficam, para o desenho nao sair vazio."""
    pacotes = [_pacote("A"), _pacote("B")]
    g = RA.grafo_de_dependencia(pacotes, [])
    assert g.count("<g class='arq-no") == 2 and "fora do desenho" not in g


def test_a_ordem_dentro_da_coluna_aproxima_quem_se_liga():
    """Duas cadeias paralelas: A1 -> B1 e A2 -> B2. Pela ordem alfabetica invertida das pontas, as linhas cruzariam."""
    colunas = {0: ["A1", "A2"], 1: ["B2x", "B1x"]}
    vizinhos = {"A1": {"B1x"}, "A2": {"B2x"}, "B1x": {"A1"}, "B2x": {"A2"}}
    RA._ordenar_colunas(colunas, vizinhos)
    assert [colunas[0].index("A1") < colunas[0].index("A2"), colunas[1].index("B1x") < colunas[1].index("B2x")] in ([True, True], [False, False])


def test_o_desenho_e_sempre_o_mesmo_para_a_mesma_entrada():
    pacotes, deps = _produto(EM_CAMADAS + [("Web", "Api"), ("Servico", "Aplicacao"), ("Servico", "Infra")])
    assert RA.grafo_de_dependencia(pacotes, deps) == RA.grafo_de_dependencia(list(reversed(pacotes)), list(reversed(deps)))


def test_muitos_namespaces_o_grafo_da_lugar_a_um_aviso_que_aponta_a_matriz():
    muitos = json.loads(json.dumps(DOC))
    base = muitos["namespaces"][0]
    muitos["namespaces"] = [{**base, "nome": f"Ns{i:02d}", "usa": [], "usadoPor": []} for i in range(RA.LIMITE_DO_GRAFO + 1)]
    muitos["dependencias"]["namespaces"] = []
    h = RA.secao(muitos)
    assert "virariam um novelo" in h and "<h4>Entre namespaces</h4>" not in h


# ------------------------------------------------------------------ tipos, ciclos e a aba inteira
def test_listas_de_tipos():
    t = RA.tipos_que_merecem_olhar(DOC["tipos"])
    assert "Tipos mais usados" in t and "Tipos que juntam coisas que não conversam" in t
    divididos = t.split("Tipos que juntam coisas")[1]
    assert "SemCoesao" in divididos and "Coesao.<wbr>Coesa<" not in divididos


def test_ciclos_listam_os_namespaces_e_resumem_os_tipos():
    c = RA.ciclos_html(DOC)
    assert f"{IDA}, {VOLTA}" in c and "1 ciclo(s) entre tipos" in c
    sem = {**DOC, "ciclos": {"namespaces": [], "tipos": []}}
    assert "Nenhum ciclo" in RA.ciclos_html(sem)


def test_a_aba_nao_carrega_nada_de_fora_e_escapa_os_nomes():
    # url(#...) e referencia a seta definida no proprio SVG; qualquer outra url( buscaria algo de fora
    assert not re.search(r"https?://|<script|<link|@import|url\((?!#)|\bon\w+=", HTML)
    feio = json.loads(json.dumps(DOC))
    feio["namespaces"][0]["nome"] = "<img src=x onerror=alert(1)>"
    assert "<img" not in RA.secao(feio)


def test_relatorio_inteiro_so_inclui_os_desenhos_quando_ha_arquitetura(tmp_path):
    sem = R.gerar("fx", "main", "0" * 40, [], tmp_path / "sem.html", 1.0).read_text(encoding="utf-8")
    assert "arq-dsm" not in sem and "arq-grafo" not in sem
    from depsnitch import etapa_estrutura as E
    from depsnitch.nucleo import Estado, Resultado
    r = Resultado(E.NOME, E.CATEGORIA, Estado.OK, 1.0, "ok", E.achados_da_analise(DOC))
    com = R.gerar("fx", "main", "0" * 40, [r], tmp_path / "com.html", 1.0, arquitetura=DOC).read_text(encoding="utf-8")
    assert "Matriz de dependência entre namespaces" in com and com.count("<script>") == 1
    assert not re.search(r"(src|href)=['\"]https?://", com.split("</style>")[1].split("<script>")[0].replace("gitlab", ""))


def test_namespace_global_aparece_com_nome_no_relatorio_e_vazio_no_documento():
    """O Program de um Program.cs sem classe mora no namespace de nome vazio. No desenho ele precisa de nome."""
    assert any(n["nome"] == "" for n in DOC["namespaces"])
    nomeado = RA.com_namespace_global_nomeado(DOC)
    assert sorted(n["nome"] for n in nomeado["namespaces"])[0] == RA.NAMESPACE_GLOBAL
    assert {"de": RA.NAMESPACE_GLOBAL, "para": "Fx.Exe", "tipos": 2} in nomeado["dependencias"]["namespaces"]
    assert any(n["nome"] == "" for n in DOC["namespaces"])           # o documento original nao foi alterado
    html = RA.secao(DOC)
    assert "(namespace global)" in html and "data-de=''" not in html


def _tipo_de_lista(nome, ca, gerado=False, arquivo="src/A.cs"):
    return {"nome": nome, "ca": ca, "ce": 1, "ceNoProduto": 1, "rank": 1.0, "gruposDeCoesao": 3, "metodos": 4, "campos": 2,
            "arquivo": arquivo, "linha": 1, "gerado": gerado}


def test_tipo_gerado_por_ferramenta_fica_fora_das_listas_e_e_contado():
    """O tipo mais usado e gerado (como um cliente SOAP commitado): nao entra em nenhuma das tres listas."""
    tipos = [_tipo_de_lista("Cliente.Resposta", 138, gerado=True, arquivo="src/Reference.cs"),
             _tipo_de_lista("Cliente.Canal", 9, gerado=True, arquivo=None),
             _tipo_de_lista("Dominio.Pedido", 7)]
    html = RA.tipos_que_merecem_olhar(tipos)
    assert "Dominio.<wbr>Pedido" in html and "Cliente.<wbr>Resposta" not in html and "Cliente.<wbr>Canal" not in html
    assert "<b>2 tipo(s) gerado(s) por ferramenta</b>" in html
    assert "1 de src/Reference.cs" in html and "1 sem arquivo no repositório (gerados durante o build)" in html


def test_sem_tipo_gerado_nao_ha_nota():
    assert RA.nota_dos_gerados([_tipo_de_lista("Dominio.Pedido", 7)]) == ""
    assert "gerado(s) por ferramenta" in RA.secao(DOC)               # a fixture tem dois


def _metodo_de_lista(tipo, nome, acima, gerado=False, fonte=31):
    return {"tipo": tipo, "nome": nome, "assembly": "A", "arquivo": "src/A.cs", "linha": 7, "gerado": gerado,
            "complexidadeDeFonte": fonte, "complexidadeIl": 61, "linhasLogicas": 80, "parametros": 2, "acima": acima}


def test_metodos_que_merecem_olhar_destaca_o_numero_que_passou_e_omite_os_gerados():
    html = RA.metodos_que_merecem_olhar([
        _metodo_de_lista("N.Grande", "Enrolado(System.Int32)", ["complexidadeDeFonte", "linhasLogicas"]),
        _metodo_de_lista("N.Cliente", "Chamar()", ["complexidadeIl"], gerado=True),
        _metodo_de_lista("N.Outro", "SemFonte()", ["complexidadeIl"], fonte=None),
    ])
    assert "<b>2 método(s)</b>" in html and "Chamar()" not in html
    assert "<b class='arq-acima'>31</b>" in html and "<b class='arq-acima'>80</b>" in html
    assert "<td class='num'>2</td>" in html                          # parametros nao passou: sem destaque
    assert "<td class='num'>—</td>" in html                          # complexidade de fonte nao registrada: travessao
    assert "src/A.cs:7" in html


def test_sem_metodo_acima_do_limiar_o_relatorio_diz_isso():
    assert "Nenhum método passa dos limiares" in RA.metodos_que_merecem_olhar([])
    assert "Métodos que merecem olhar" in RA.secao(DOC)


# ------------------------------------------------------------------ limiares da corrida (AB#10892, ADR-0018)
def test_o_relatorio_diz_o_limiar_que_a_corrida_usou():
    metodo = _metodo_de_lista("N.Grande", "Enrolado(System.Int32)", ["complexidadeDeFonte"])
    de_partida = RA.metodos_que_merecem_olhar([metodo])
    assert "complexidade de fonte acima de 15" in de_partida and "São os limiares do NDepend" in de_partida

    trocado = RA.metodos_que_merecem_olhar([metodo], limiares={"complexidadeDeFonte": 10, "linhasLogicas": 30})
    assert "complexidade de fonte acima de 10" in trocado and "mais de 30 linhas lógicas" in trocado
    assert "complexidade no binário acima de 20" in trocado           # o que nao foi trocado segue o de partida
    assert "acima de 10,5" in RA.metodos_que_merecem_olhar([metodo], limiares={"complexidadeDeFonte": 10.5})
    assert "declarou no <code>.depsnitch.yml</code>" in trocado and "os do NDepend são 15, 20, 20, 5, 4 e 8" in trocado
    assert "aninhamento acima de 4 ou mais de 8 variáveis" in de_partida


def test_documento_gravado_antes_dos_limiares_ainda_vira_relatorio():
    """Sem `limiares` no documento e sem `acima` nos tipos: valem os de partida, e o cartao de tipos nao aparece,
    porque dizer "nenhum tipo passa" sem ter olhado seria mentira."""
    antigo = {k: v for k, v in DOC.items() if k != "limiares"}
    antigo["tipos"] = [{k: v for k, v in t.items() if k != "acima"} for t in DOC["tipos"]]
    html = RA.secao(antigo)
    assert "Tipos acima do limiar" not in html and "Tipos acima do limiar" in HTML
    assert "complexidade de fonte acima de 15" in RA.metodos_que_merecem_olhar(
        [_metodo_de_lista("N.Grande", "Enrolado()", ["complexidadeDeFonte"])], limiares=antigo.get("limiares"))
    assert html == HTML.replace(RA.tipos_acima_do_limiar(DOC["tipos"]), "")


def test_limiar_de_distancia_aparece_no_desenho_e_na_tabela():
    doc = analise.analisar(ESTRUTURA, limiares={"distancia": 0.5})
    html = RA.secao(doc)
    assert "acima de 0,5 merece olhar" in html and "acima de 0,7 merece olhar" in HTML
    assert html.count("arq-selo arq-") > HTML.count("arq-selo arq-")   # Fx.Nucleo.Dominio saiu do equilibrio


# ------------------------------------------------------------------ tipos acima do limiar (AB#10892, ADR-0018)
def _tipo_acima(nome, acima, gerado=False, heranca=2, ce=12, lcom=0.4, lcom_hs=0.5):
    return {**_tipo_de_lista(nome, 3, gerado=gerado), "profundidadeDeHeranca": heranca, "ce": ce, "lcom": lcom, "lcomHs": lcom_hs,
            "acima": acima}


def test_tipos_acima_do_limiar_destaca_o_numero_que_passou_e_omite_os_gerados():
    html = RA.tipos_acima_do_limiar([
        _tipo_acima("Dominio.Tudo", ["dependenciasDoTipo", "lcom"], ce=73, lcom=0.91),
        _tipo_acima("Cliente.Canal", ["dependenciasDoTipo"], gerado=True, ce=140),
        _tipo_acima("Tela.Base", ["profundidadeDeHeranca"], heranca=7, lcom=None),
        _tipo_acima("Dominio.Pedido", []),
    ])
    assert "<b>2 tipo(s)</b>" in html and "Cliente.<wbr>Canal" not in html and "Dominio.<wbr>Pedido" not in html
    assert "<b class='arq-acima'>73</b>" in html and "<b class='arq-acima'>0,91</b>" in html and "<b class='arq-acima'>7</b>" in html
    assert "<td class='num'>12</td>" in html                         # dependencias de Tela.Base nao passou: sem destaque
    assert "<td class='num'>—</td>" in html                          # lcom que nao se aplica: travessao
    assert html.index("Dominio.<wbr>Tudo") < html.index("Tela.<wbr>Base")   # quem passa de mais limiares vem primeiro
    assert "6 ou mais classes base, mais de 50 dependências, LCOM acima de 0,8 ou LCOM HS acima de 1." in html
    assert "São os limiares do NDepend." in html


def test_tipos_acima_do_limiar_diz_o_limiar_que_a_corrida_usou():
    html = RA.tipos_acima_do_limiar([_tipo_acima("Dominio.Tudo", ["dependenciasDoTipo"], ce=40)],
                                    limiares={"dependenciasDoTipo": 30, "profundidadeDeHeranca": 4})
    assert "4 ou mais classes base, mais de 30 dependências" in html
    assert "declarou no <code>.depsnitch.yml</code>; os do NDepend são 6, 50, 0,8 e 1, na mesma ordem." in html
    assert "Acima de 30 no total é dependência demais." in RA.tipos_que_merecem_olhar(
        [_tipo_de_lista("Dominio.Pedido", 7)], limiar_de_dependencias=30)


def test_sem_tipo_acima_do_limiar_o_relatorio_diz_isso():
    assert "Nenhum tipo passa dos limiares" in RA.tipos_acima_do_limiar([_tipo_acima("Dominio.Pedido", [])])
    assert "Nenhum tipo passa dos limiares" in HTML                   # a fixture nao tem tipo acima


def test_lista_longa_de_tipos_mostra_os_primeiros_e_diz_onde_esta_o_resto():
    html = RA.tipos_acima_do_limiar([_tipo_acima(f"N.T{i:02}", ["dependenciasDoTipo"], ce=60 + i) for i in range(20)])
    assert "<b>20 tipo(s)</b>" in html and "Aparecem os 15 primeiros" in html
    assert "N.<wbr>T19" in html and "N.<wbr>T04" not in html          # os de maior dependencia primeiro


# ------------------------------------------------------------------ camadas (AB#10904, ADR-0019)
FX_CAMADAS = {
    "dominio": {"assemblies": [], "namespaces": ["Fx.Nucleo.Dominio"]},
    "servicos": {"assemblies": [], "namespaces": ["Fx.Nucleo.Servicos"]},
    "app": {"assemblies": ["Fx.App"], "namespaces": []},
}


def test_sem_camada_declarada_o_relatorio_diz_como_declarar():
    assert "ainda não declarou as suas camadas" in HTML and "docs/camadas.md" in HTML


def test_cartao_de_camadas_mostra_tamanho_quem_usa_quem_e_os_tipos_sem_camada():
    doc = analise.analisar(ESTRUTURA, camadas=FX_CAMADAS)
    html = RA.camadas_html(doc)
    peso = {(d["de"], d["para"]): d["tipos"] for d in doc["dependencias"]["camadas"]}
    assert "<b>servicos</b><div class='det'>namespace Fx.Nucleo.Servicos</div>" in html
    assert "<b>app</b><div class='det'>assembly Fx.App</div>" in html
    assert f"dominio ({peso[('servicos', 'dominio')]})" in html
    assert f"<b>{doc['resumo']['tiposSemCamada']} tipo(s) sem camada</b>, de {doc['resumo']['tipos']}" in html
    assert "Nenhuma regra declarada" in html and "Proibir uma dependência" in html     # camadas sem regra: diz como criar
    assert html in RA.secao(doc)


def test_com_todos_os_tipos_em_camada_o_relatorio_diz_isso():
    tudo = {"nucleo": {"assemblies": ["Fx.Nucleo"], "namespaces": []}, "app": {"assemblies": ["Fx.App"], "namespaces": []},
            "exe": {"assemblies": ["Fx.Exe"], "namespaces": []}}
    doc = analise.analisar(ESTRUTURA, camadas=tudo)
    assert doc["resumo"]["tiposSemCamada"] == 0
    assert "Todos os tipos do produto estão em alguma camada." in RA.camadas_html(doc)


def test_documento_gravado_antes_das_camadas_nao_ganha_o_cartao():
    antigo = {k: v for k, v in DOC.items() if k != "camadas"}
    assert RA.camadas_html(antigo) == "" and "<h3>Camadas</h3>" not in RA.secao(antigo)


# ------------------------------------------------------------------ dependencia proibida (AB#10905, ADR-0020)
def test_regras_no_relatorio_mostram_a_quebrada_com_as_ligacoes_e_a_cumprida():
    doc = analise.analisar(ESTRUTURA, camadas=FX_CAMADAS, proibido=[("servicos", "dominio"), ("dominio", "servicos")])
    html = RA.camadas_html(doc)
    quebrada = doc["regrasDeCamada"][0]
    assert "<b>1 de 2 regra(s) quebrada(s).</b>" in html
    assert f"<b>servicos</b> não pode usar <b>dominio</b>: <span class='arq-selo arq-erro'>quebrada</span> em <b>{quebrada['violacoes']} ligação(ões)</b>" in html
    assert "<b>dominio</b> não pode usar <b>servicos</b>: <span class='arq-ok'>cumprida</span>" in html
    primeira = quebrada["ligacoes"][0]
    assert f"{primeira['de']}</span> usa <span class='arq-nome'>{primeira['para']}" in html
    assert f"{primeira['arquivo']}:{primeira['linha']}" in html
    assert "não reprova a corrida" in html


def test_todas_as_regras_cumpridas_o_relatorio_diz_isso():
    doc = analise.analisar(ESTRUTURA, camadas=FX_CAMADAS, proibido=[("dominio", "servicos"), ("dominio", "app")])
    assert "<b>As 2 regra(s) estão cumpridas.</b>" in RA.camadas_html(doc)


def test_muitas_ligacoes_mostram_as_dez_primeiras_e_dizem_onde_esta_o_resto():
    regra = {"de": "api", "para": "infra", "violacoes": 12, "ligacoesDeGerados": 3,
             "ligacoes": [{"de": f"A.T{i:02}", "para": "I.Repo", "arquivo": "src/A.cs", "linha": i} for i in range(12)]}
    html = RA.regras_de_camada_html({"regrasDeCamada": [regra]})
    assert "A.T09" in html and "A.T10" not in html and "Aparecem as 10 primeiras" in html
    assert "Fora da conta: 3 ligação(ões) que saem de tipo gerado" in html


def test_documento_gravado_antes_das_regras_nao_ganha_a_secao():
    doc = analise.analisar(ESTRUTURA, camadas=FX_CAMADAS)
    antigo = {k: v for k, v in doc.items() if k != "regrasDeCamada"}
    assert "Dependências proibidas" not in RA.camadas_html(antigo) and "<h3>Camadas</h3>" in RA.camadas_html(antigo)


# ------------------------------------------------------------------ excecao a uma regra (AB#10906, ADR-0021)
def _regra(violacoes, excecoes):
    return {"de": "api", "para": "infra", "violacoes": violacoes, "ligacoesDeGerados": 0,
            "ligacoesEmExcecao": sum(e["ligacoes"] for e in excecoes), "excecoes": excecoes,
            "ligacoes": [{"de": f"Api.T{i}", "para": "Infra.Repo", "arquivo": "src/A.cs", "linha": i} for i in range(violacoes)]}


def test_excecao_aparece_na_regra_com_o_motivo_e_quantas_ligacoes_cobre():
    html = RA.regras_de_camada_html({"regrasDeCamada": [_regra(1, [
        {"tipo": "Api.Montagem", "motivo": "ponto de montagem <DI>", "ligacoes": 2}])]})
    assert "Exceção: <span class='arq-nome'>Api.Montagem</span>, 2 ligação(ões)." in html
    assert "Motivo: ponto de montagem &lt;DI&gt;" in html            # o motivo e texto do dev: sai escapado
    assert "quebrada</span> em <b>1 ligação(ões)</b>" in html


def test_regra_so_com_ligacoes_em_excecao_sai_cumprida_dizendo_quantas():
    html = RA.regras_de_camada_html({"regrasDeCamada": [_regra(0, [{"tipo": "Api.Montagem", "motivo": "ponto de montagem", "ligacoes": 28}])]})
    assert "<span class='arq-ok'>cumprida</span>, 28 ligação(ões), todas em exceção." in html
    assert "<b>As 1 regra(s) estão cumpridas.</b>" in html


def test_excecao_sem_uso_e_marcada_para_sair_do_arquivo():
    html = RA.regras_de_camada_html({"regrasDeCamada": [_regra(0, [{"tipo": "Api.Antigo", "motivo": "legado", "ligacoes": 0}])]})
    assert "<span class='arq-selo arq-aviso'>sem uso</span>" in html and "pode sair do <code>.depsnitch.yml</code>" in html


def test_documento_gravado_antes_das_excecoes_ainda_mostra_as_regras():
    antiga = {k: v for k, v in _regra(1, []).items() if k not in ("excecoes", "ligacoesEmExcecao")}
    html = RA.regras_de_camada_html({"regrasDeCamada": [antiga, {**antiga, "violacoes": 0, "ligacoes": []}]})
    assert "quebrada" in html and "cumprida</span>, nenhuma ligação." in html and "Exceção" not in html


# ------------------------------------------------------------------ leitura da aba (AB#10918, ADR-0029)
import pytest   # noqa: E402

from depsnitch.arquitetura import comparacao as _CP   # noqa: E402


def _comparado(agora, antes):
    return _CP.comparar(agora, antes)


def _doc_minimo(regras=(), ciclos=(), metodos=(), tipos=()):
    return {"regrasDeCamada": [dict(r) for r in regras], "tipos": [dict(t) for t in tipos], "metodos": [dict(m) for m in metodos],
            "ciclos": {"namespaces": [list(c) for c in ciclos], "tipos": []}}


def _regra_min(ligacoes):
    return {"de": "aplicacao", "para": "infra", "violacoes": len(ligacoes), "ligacoesDeGerados": 0, "ligacoesEmExcecao": 0,
            "excecoes": [], "ligacoes": [{"de": a, "para": b, "arquivo": "src/A.cs", "linha": 1} for a, b in ligacoes]}


def test_a_aba_tem_indice_e_cada_secao_tem_titulo_e_frase():
    html = RA.secao(DOC)
    for sid, titulo in [("divida", "Dívida e tendência"), ("camadas", "Camadas e regras"), ("estrutura", "Estrutura"), ("onde", "Onde mexer")]:
        assert f"<a href='#arq-{sid}' data-arq-ir='arq-{sid}'>{titulo}</a>" in html
        assert f"<section class='arq-sec' id='arq-{sid}'><header class='arq-sec-cab'><p class='arq-sec-tit'>{titulo}</p>" in html
    assert html.count("class='arq-sec-guia'") == html.count("<section class='arq-sec'")
    assert html.index("id='arq-divida'") < html.index("id='arq-camadas'") < html.index("id='arq-estrutura'") < html.index("id='arq-onde'")


def test_secao_sem_conteudo_nao_aparece_nem_no_indice():
    """Documento sem comparacao e sem linha de base nao tem o que dizer em "Esta branch"."""
    assert "arq-branch" not in RA.secao(DOC) and "Esta branch" not in RA.secao(DOC)
    com = {**DOC, "linhaDeBase": {"estado": "semBase", "motivo": "o commit analisado ja esta em main"}}
    assert "<a href='#arq-branch' data-arq-ir='arq-branch'>Esta branch</a>" in RA.secao(com)


def test_os_numeros_de_tamanho_viram_uma_linha_de_contexto():
    html = RA.secao(DOC)
    assert "<p class='arq-contexto'><b>3</b> assemblies · <b>8</b> namespaces · <b>23</b> tipos" in html


def test_o_bloco_da_branch_soma_os_tres_e_diz_que_piorou():
    agora = _doc_minimo([_regra_min([("A.Antigo", "I.Repo"), ("A.Novo", "I.Repo")])], ciclos=[("Loja.A", "Loja.B")])
    antes = _doc_minimo([_regra_min([("A.Antigo", "I.Repo")])])
    doc = {**_comparado(agora, antes), "linhaDeBase": {"estado": "comBase", "commit": "b" * 40, "ramo": "main", "origem": "cache"}}
    html = RA.branch_html(doc)
    assert "<b>Esta branch piorou a arquitetura em 3 ponto(s).</b>" in html
    assert "<b>1</b><span>ligação(ões) proibida(s) nova(s)</span>" in html
    assert "<b>2</b><span>namespace(s) que entraram em ciclo</span>" in html
    assert "<b>0</b><span>método(s) ou tipo(s) que passaram de um limiar</span>" in html
    assert html.count("arq-n-erro") == 2 and html.count("arq-n-ok") == 1            # dois pioraram, um nao
    assert html.count("✕") == 2 and html.count("✓") == 1                            # o estado nao depende so da cor
    assert "Linha de base:" in html


def test_o_bloco_da_branch_que_nao_piorou_diz_isso():
    regra = _regra_min([("A.Antigo", "I.Repo")])
    doc = _comparado(_doc_minimo([regra]), _doc_minimo([regra]))
    html = RA.branch_html(doc)
    assert "<b>Esta branch não piorou a arquitetura.</b>" in html and "arq-n-erro" not in html and html.count("✓") == 3


def test_o_bloco_da_branch_conta_como_o_gate_renomeacao_nao_e_ligacao_nova():
    doc = _comparado(_doc_minimo([_regra_min([("A.NomeNovo", "I.Repo")])]), _doc_minimo([_regra_min([("A.NomeVelho", "I.Repo")])]))
    html = RA.branch_html(doc)
    assert "<b>0</b><span>ligação(ões) proibida(s) nova(s)</span><small>0 corrigida(s), 1 renomeação(ões)</small>" in html
    assert "não piorou a arquitetura" in html


def test_o_bloco_da_branch_sem_comparacao_mostra_so_o_motivo():
    doc = {**_CP.comparar(_doc_minimo([_regra_min([("A.X", "I.Repo")])]), None),
           "linhaDeBase": {"estado": "semBase", "motivo": "o commit analisado ja esta em main: nao ha branch para comparar"}}
    html = RA.branch_html(doc)
    assert "Sem linha de base:" in html and "arq-nums" not in html
    assert RA.branch_html(_doc_minimo()) == ""                                  # sem comparacao e sem linha de base: nada a dizer


@pytest.mark.parametrize("nome, curto", [
    ("Loja.Infra.Dados.LojaContext.OnModelCreating(Microsoft.EntityFrameworkCore.ModelBuilder)", "LojaContext.OnModelCreating(…)"),
    ("Loja.Modelos.Chamada..ctor(System.String,System.Int32)", "Chamada, construtor"),
    ("Loja.Modelos.Chamada..cctor()", "Chamada, construtor estático"),
    ("Loja.Pedidos.Fechar()", "Pedidos.Fechar()"),
    ("Loja.Dominio.Pedido", "Dominio.Pedido"),
    ("Program (Loja.Api)", "Program (Loja.Api)"),                        # o assembly que desempata o nome nao e parametro
    ("Loja.Worker (Loja.Servico).Rodar(System.Int32)", "Worker.Rodar(…)"),
    ("Solto", "Solto"),
])
def test_nome_curto_para_lista_estreita(nome, curto):
    assert RA._nome_de_lista(nome) == curto


def test_a_nota_tem_cor_e_rotulo():
    from depsnitch.arquitetura import divida as _D
    base = {"metodos": [], "tipos": [{"nome": "Loja.X", "gerado": False, "pontosDeSequencia": 1000, "acima": []}]}
    limpo = RA.divida_html(_D.calcular(dict(base)))
    assert "arq-heroi arq-n-ok'><b>A</b><span>nota, de A a E</span>" in limpo
    ruim = RA.divida_html(_D.calcular({**base, "ciclos": {"namespaces": [["A", "B"]] * 40, "tipos": []}}))
    assert "arq-heroi arq-n-erro'><b>E</b><span>nota, de A a E</span>" in ruim      # 4.800 min sobre 8.640: 55,6%


def test_a_matriz_fica_numa_caixa_com_cabecalho_fixo_e_a_tendencia_tem_eixo():
    assert "class='arq-rolagem arq-dsm-caixa'" in HTML and ".arq-dsm thead th{position:sticky" in RA.CSS
    assert RA._teto_redondo(2.7) == 5 and RA._teto_redondo(13.7) == 20 and RA._teto_redondo(0.4) == 0.5 and RA._teto_redondo(0) == 1


# ------------------------------------------------------------------ ver um projeto so (AB#10920, ADR-0031)
REGRAS_FX = dict(camadas={"dominio": {"assemblies": [], "namespaces": ["Fx.Nucleo.Dominio"]},
                          "servicos": {"assemblies": [], "namespaces": ["Fx.Nucleo.Servicos"]}},
                 proibido=[("servicos", "dominio")])


def test_com_mais_de_um_projeto_a_aba_tem_o_seletor_e_uma_pagina_por_projeto():
    html = RA.secao(DOC)
    assert "<select class='arq-seletor-projeto'" in html and "<option value=''>o produto inteiro</option>" in html
    for nome in ("Fx.App", "Fx.Exe", "Fx.Nucleo"):
        assert f"<option value='{nome}'>{nome} (" in html
        assert f"<section class='arq-projeto' data-projeto='{nome}' hidden>" in html
    assert html.count("<section class='arq-projeto'") == 3


def test_com_um_projeto_so_nao_ha_seletor():
    um = analise.analisar({**ESTRUTURA, "assemblies": [a for a in ESTRUTURA["assemblies"] if a["nome"] == "Fx.Nucleo"]})
    html = RA.secao(um)
    assert "arq-seletor" not in html and "arq-projeto" not in html


def test_sem_script_o_seletor_e_as_paginas_ficam_escondidos_e_a_aba_aparece_inteira():
    html = RA.secao(DOC)
    assert "<label class='arq-seletor' hidden>" in html
    assert ".js [hidden].arq-seletor{display:flex}" in RA.CSS and ".arq.isolado .arq-produto" in RA.CSS
    assert "<div class='arq-produto'>" in html                           # o produto inteiro continua no HTML, a vista


def test_os_numeros_do_projeto_sao_um_recorte_dos_do_produto():
    doc = analise.analisar(ESTRUTURA, limiares={"complexidadeDeFonte": 3}, **REGRAS_FX)
    por_projeto = {a["nome"]: RA.numeros_do_projeto(doc, a["nome"]) for a in doc["assemblies"]}
    assert sum(n["tipos"] for n in por_projeto.values()) == doc["resumo"]["tipos"]
    assert sum(n["linhasLogicas"] for n in por_projeto.values()) == doc["divida"]["linhasLogicas"]
    assert sum(n["metodosAcima"] for n in por_projeto.values()) == doc["resumo"]["metodosAcimaDoLimiar"]
    assert sum(len(n["ligacoes"]) for n in por_projeto.values()) == doc["resumo"]["ligacoesProibidas"] > 0
    # as ligacoes proibidas saem todas do Fx.Nucleo, que e onde estao as duas camadas
    assert [nome for nome, n in por_projeto.items() if n["ligacoes"]] == ["Fx.Nucleo"]


def test_a_divida_dos_projetos_mais_a_dos_ciclos_e_a_do_produto():
    doc = analise.analisar(ESTRUTURA, limiares={"complexidadeDeFonte": 3}, **REGRAS_FX)
    dos_projetos = sum(RA.numeros_do_projeto(doc, a["nome"])["dividaMinutos"] for a in doc["assemblies"])
    dos_ciclos = next(p["minutos"] for p in doc["divida"]["porProblema"] if p["problema"] == "cicloEntreNamespaces")
    assert dos_ciclos == 120 and dos_projetos > 0
    assert dos_projetos + dos_ciclos == pytest.approx(doc["divida"]["minutos"], abs=1)     # a diferenca e so o arredondamento


def test_projeto_sem_nada_acima_do_limiar_diz_isso():
    html = RA.projeto_html(DOC, next(a for a in DOC["assemblies"] if a["nome"] == "Fx.App"))
    assert "Nenhum tipo ou método deste projeto passa de um limiar." in html
    assert "<b>0 min</b><span>dívida deste projeto</span>" in html and "0% da dívida do produto" in html


def test_a_pagina_do_projeto_mostra_quem_ele_usa_os_namespaces_e_as_ligacoes_proibidas():
    doc = analise.analisar(ESTRUTURA, **REGRAS_FX)
    nucleo = RA.projeto_html(doc, next(a for a in doc["assemblies"] if a["nome"] == "Fx.Nucleo"))
    assert "<h3>Fx.Nucleo" in nucleo and "<h4>É usado por (" in nucleo and "Fx.App</span>" in nucleo
    assert "data-arq-projeto='' hidden>← voltar ao produto inteiro</button>" in nucleo     # nome vazio = o produto inteiro
    assert "Fx.Nucleo.Ciclo.Ida <span class='arq-selo arq-erro'>↺ ciclo</span>" in nucleo
    assert "Dependências proibidas que saem deste projeto" in nucleo and "servicos não pode usar dominio" in nucleo
    n = RA.numeros_do_projeto(doc, "Fx.Nucleo")
    assert f"<b>{len(n['ligacoes'])}</b><span>ligação(ões) proibida(s) que saem dele</span>" in nucleo
    app = RA.projeto_html(doc, next(a for a in doc["assemblies"] if a["nome"] == "Fx.App"))
    assert "Dependências proibidas que saem deste projeto" not in app and "<h4>Usa (1)</h4>" in app


def test_com_comparacao_a_pagina_diz_o_que_a_branch_mudou_no_projeto():
    doc = analise.analisar(ESTRUTURA, limiares={"complexidadeDeFonte": 3}, **REGRAS_FX)
    sem = RA.projeto_html(doc, next(a for a in doc["assemblies"] if a["nome"] == "Fx.Exe"))
    assert "Nesta branch, neste projeto" not in sem
    vazio = analise.analisar({**ESTRUTURA, "assemblies": [a for a in ESTRUTURA["assemblies"] if a["nome"] != "Fx.Exe"]},
                             limiares={"complexidadeDeFonte": 3}, **REGRAS_FX)
    _CP.comparar(doc, vazio)                                              # na base o Fx.Exe nao existia: tudo dele e novo
    exe = RA.projeto_html(doc, next(a for a in doc["assemblies"] if a["nome"] == "Fx.Exe"))
    cruzaram = RA.numeros_do_projeto(doc, "Fx.Exe")["cruzaram"]
    assert cruzaram > 0 and f"{cruzaram} método(s) ou tipo(s) que passaram de um limiar" in exe
    assert "passou nesta branch</span>" in exe
    nucleo = RA.projeto_html(doc, next(a for a in doc["assemblies"] if a["nome"] == "Fx.Nucleo"))
    assert "Nada piorou aqui." in nucleo


def test_so_a_ficha_do_grafo_de_assemblies_abre_o_projeto():
    com = RA.grafo_de_dependencia(DOC["assemblies"], DOC["dependencias"]["assemblies"], abre_projeto=True)
    sem = RA.grafo_de_dependencia(DOC["namespaces"], DOC["dependencias"]["namespaces"])
    assert "data-arq-projeto='Fx.Nucleo' hidden>ver só este projeto</button>" in com and "data-arq-projeto" not in sem
    html = RA.secao(DOC)
    assert html.count("ver só este projeto") == com.count("ver só este projeto") > 0     # o grafo de namespaces nao ganha o botao


# ------------------------------------------------------------------ records com muitos campos (ADR-0058)
def test_o_cartao_dos_records_diz_que_nao_contam_na_divida_e_some_quando_nao_ha_nenhum():
    from depsnitch import relatorio_arquitetura as RA2
    doc = {"limiares": {}, "recordsComMuitosCampos": [
        {"tipo": "Loja.Pedido", "assembly": "Loja", "arquivo": "src/Loja/Pedido.cs", "linha": 7, "campos": 9, "gerado": False},
        {"tipo": "Loja.Gerado", "assembly": "Loja", "arquivo": None, "linha": None, "campos": 12, "gerado": True}]}
    h = RA2.records_com_muitos_campos(doc)
    assert "<b>1 record(s)</b>" in h and "Não contam na dívida técnica" in h and "src/Loja/Pedido.cs:7" in h and "Loja.Gerado" not in h
    assert RA2.records_com_muitos_campos({"recordsComMuitosCampos": []}) == "" and RA2.records_com_muitos_campos({}) == ""


def test_a_tabela_de_metodos_mostra_aninhamento_variaveis_e_comentario_e_o_cartao_dos_sem_chamada():
    from depsnitch import relatorio_arquitetura as RA3
    m = {"tipo": "Loja.Pedido", "nome": "Fechar()", "arquivo": None, "linha": None, "gerado": False, "complexidadeDeFonte": 18,
         "complexidadeIl": 22, "linhasLogicas": 30, "parametros": 2, "aninhamentoDeFonte": 4, "variaveis": 9,
         "linhasDeComentario": 10, "acima": ["complexidadeDeFonte"]}
    h = RA3.metodos_que_merecem_olhar([m])
    assert ">aninhamento</th>" in h and ">variáveis</th>" in h and ">comentário</th>" in h and ">25%</td>" in h
    antigo = {k: v for k, v in m.items() if k not in ("aninhamentoDeFonte", "variaveis", "linhasDeComentario")}
    assert RA3.metodos_que_merecem_olhar([antigo]).count("<td class='num'>—</td>") == 3      # corrida antiga: traco
    c = RA3.metodos_sem_chamada_html({"metodosSemChamada": [{"tipo": "Loja.Pedido", "metodo": "Esquecido()", "arquivo": "src/P.cs",
                                                            "linha": 9, "linhasLogicas": 3}]})
    assert "<h3>Métodos privados que ninguém chama</h3>" in c and "src/P.cs:9" in c and RA3.metodos_sem_chamada_html({}) == ""
