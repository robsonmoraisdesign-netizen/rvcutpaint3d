# RV PaintCut 3D 0.4

Editor desktop experimental de máscaras e cortes para impressão 3D. A interface usa Python 3.12 e Qt. VTK, NumPy, SciPy e Manifold executam as operações principais em código compilado. Os modelos ficam no computador.

## Pintura e curvas na versão 0.4

1. Abra o 3MF e enquadre os detalhes que deseja editar. A lista lateral mostra cada filamento, código de cor e número de faces, incluindo filamentos sem uso. Selecione a cor do próximo traço ou use **Destacar cor** para atenuar as outras. O pincel tem diâmetro em mm. Ao mudar de cor com uma camada já pintada, a próxima marca aditiva cria uma camada.
2. Escolha **Vetorizar cor** para abrir o editor ou **Vetorizar cores visíveis** para criar uma camada por filamento visível na vista atual. A segunda opção preserva as faces e as cores até a primeira edição. Selecione a camada e escolha **Editar nós**. A lista de cores seleciona o vetor mais alto dessa cor quando houver vários.
3. Mova os nós ou as alças. Shift ao arrastar cria duas alças. Dê dois cliques sobre uma curva para inserir um nó. Delete remove o nó selecionado. Use a roda para zoom, o botão direito para deslocamento, Ctrl+Z para desfazer e **Selecionar ilha** para trocar de contorno. Confirme em **Aplicar**. Salve em RVP para reabrir a projeção e as alças. O 3MF exportado recebe cores por face.
4. Em um modelo oco, gire antes de vetorizar outra vista. O editor lê a primeira interseção por pixel e simplifica o limite. Detalhes menores que poucos pixels podem sumir. Cada camada guarda a vista e o contorno inicial, e aplica a diferença de área com as curvas editadas. Ao encolher, a cor de reposição vem da vizinha mais próxima na projeção. Essa aproximação pode escolher outra peça próxima. Confira o resultado em 3D e use Ctrl+Z para voltar.
5. Cada vista é independente. Bordas de duas camadas não estão vinculadas. Ocultar uma camada vetorial oculta suas correções e preserva a pintura de origem. O refinamento das edições acrescenta até 90 mil faces antes de atingir o limite de 2 milhões para iniciar o refinamento. A edição usa até 6 milhões de pixels e 1.500 contornos por cor. Em modelos grandes aproxime a região de interesse.

## Interface

A janela, a abertura e o ícone usam a marca RV PaintCut 3D. Pressione **F1** para ver os exemplos de pintura, contornos, corte e navegação. A aba **Camadas** controla a ordem e a visibilidade. **Marcas** permite transferir ou excluir um desenho e refinar a malha. **Grupos** guarda uma seleção para reutilização. Os desenhos ativos são preservados ao repetir um clique na ferramenta ou cancelar a mudança de modo.

O desktop continua funcionando localmente. O diretório `kernel` contém uma primeira função geométrica em Rust compilável para WebAssembly, ainda fora do caminho de produção. Veja [testes e limites](TESTES.md) e [processo de revisão](AGENTS.md).

## Abrir

No pacote portátil para Windows 10/11 x64, extraia tudo e execute **Iniciar.cmd**. O pacote inclui a pasta runtime. Use drivers com OpenGL 3.2 ou superior.

Para executar a partir do código do GitHub, instale Python 3.12 de 64 bits e use um ambiente virtual. No Windows, abra o terminal na pasta do projeto.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

No Linux, use python3.12 -m venv .venv e substitua o caminho do Python por .venv/bin/python. O iniciador portátil depende do runtime incluído no pacote e não é necessário para executar pelo código.

## Pintura no braço, manga ou pulseira

**Para pintar em volta da peça**, escolha a cor da camada, selecione Caneta ou Bézier e escolha **Snap na face** e **Dois contornos**. Clique sobre a pele junto à manga. Gire com o botão direito e continue dando a volta, colocando mais pontos nas curvas. Feche no primeiro ponto ou com Enter. Repita junto à luva. Ao fechar o segundo contorno, a cor é aplicada na região que toca os dois limites. Faça os dois contornos na mesma malha, sem cruzá-los. O caminho acompanha as arestas da superfície. Ctrl permite inserir um ponto quando outro nó se sobrepõe na tela.

**Para pintar só a faixa projetada**, use **Plano** e **Entre duas linhas**. Trace a primeira linha aberta e pressione Enter. Repita na outra borda. O programa liga as extremidades e aplica a cor. O plano fica paralelo à vista do primeiro clique, com distância em milímetros ao centro do modelo. O botão direito continua girando a câmera. O preenchimento usa a direção original de projeção. Desative Atravessar para proteger as faces ocultas. Para uma forma vazada, use Dois contornos no plano e desenhe um limite dentro do outro.

**Para guardar uma seleção**, use uma camada vazia e desenhe nela. Na aba Grupos, clique em Salvar e dê um nome ao conjunto. Salve o projeto RVP. O grupo é uma cópia independente da máscara da camada. Aplique o grupo em outra camada com a operação desejada. A opção Inverter usa o complemento do próximo desenho em toda a malha, inclusive no verso. Inverter máscara da camada troca o que está pintado e o que está vazio na camada ativa.

## Primeira pintura

1. Abra STL, OBJ ou 3MF. Para 3MF com vários itens de construção, selecione uma peça ou o conjunto. O vaso inicial permite praticar sem importar arquivos.
2. Gire com o botão direito, aproxime com a roda e desloque com o botão central. A projeção é ortográfica.
3. Crie uma camada, escolha **Elipse** e arraste segurando Shift. Repita para criar vários círculos. Escolha outro filamento e use **Recolorir camada** para alterar o grupo inteiro. Editar cor muda o filamento em todas as camadas que o utilizam.
4. No laço livre, solte o mouse para aplicar a cor. Use **Mover para…** para transferir uma marcação. A camada no topo prevalece. O quadrado junto ao nome alterna sua visibilidade. A subtração afeta só a camada atual. Alt subtrai durante pinceladas. A opção Alternar interior inverte a seleção onde houver sobreposição.
5. Na **Caneta**, clique em cada vértice. Em **Bézier**, arraste para definir a tangente. Mova os nós e as alças antes de concluir. Use Shift para mover o primeiro nó sem fechar o traçado. Enter conclui, Backspace remove um ponto e Esc cancela. O preenchimento usa a regra par-ímpar, inclusive em cruzamentos.
6. **Preencher** percorre faces da mesma cor ligadas por arestas até o limite de ângulo entre vizinhas. Em **Interior**, desenhe primeiro uma borda contínua com o pincel na camada ativa e clique dentro. A seleção pode escapar por falhas na borda. Ctrl+Z desfaz e Ctrl+Y refaz.
7. **Salvar projeto** guarda geometria, cores, camadas e máscaras por face em .rvp. **Exportar 3MF** grava a pintura visível. Confirme as atribuições no fatiador antes de imprimir.

## Separar o meio

Em Corte, selecione **Faixa entre duas linhas**. Desenhe uma linha da esquerda para a direita passando pelos dois limites da peça. Conclua com Enter. Faça outra linha de fora a fora. As pontas são conectadas pelo menor percurso. **Exportar peças (.zip)** gera um ZIP com o recorte e o restante alinhados. Um STL pode conter vários corpos.

Use **Contorno fechado ou anel** para uma forma ou dois limites aninhados. **Duas extremidades** recorta primeiro A e depois B do restante. Gera três arquivos, incluindo o meio. Os cortes são passantes, exigem sólidos fechados e não incluem folga ou conectores. Os STL não carregam cor. O modelo de origem permanece intacto.

## Limites da versão 0.4

- Ao concluir, as curvas viram máscaras de faces. O RVP guarda os nós das camadas vetorizadas. Os pontos originais das canetas comuns e os cortes temporários não ficam no projeto. Os grupos guardam faces, sem pesos por vértice.
- O modo Plano seleciona pelos centros projetados dos triângulos e verifica a primeira interseção de cada raio com Embree. O refinamento opcional subdivide a malha junto à projeção da borda, inclusive no verso, preservando as máscaras. Tem limite de cinco passagens e 220 mil faces adicionais por desenho, em modelos com menos de 2 milhões de faces. O pincel usa até 12 passagens e 160 mil faces novas. O Snap continua seguindo as arestas. Desfazer reverte a pintura e esse refinamento juntos.
- O Snap usa pontos de contato reais e aproxima as curvas com caminhos pelas arestas. Em malhas muito grosseiras, refine antes. Um contorno escolhe o lado de menor área. Se essa seleção atingir 20% das faces ou mais, sem inversão, revise o dourado, clique no outro lado se necessário e confirme com Enter. Dois contornos exigem limites separáveis. Malhas abertas, junções não manifold ou caminhos sobrepostos podem impedir a seleção. O desenho do plano e o Snap permitem girar durante a pintura. O modo de corte mantém a vista bloqueada.
- A importação refina malhas abaixo de 24 mil triângulos. O comando Refinar malha ×4 reinicia o histórico. O Interior antigo segue disponível para bordas desenhadas com pincel.
- O leitor e o gravador 3MF desta versão aceitam até 15 filamentos, transformação de componentes e pintura simples por triângulo. A exportação reúne o conjunto em uma malha. Não preserva mesas, perfis de impressão, suportes, texturas, modificadores ou subdivisões internas de cor. O formato .rvp é recomendado para continuar editando. A interoperabilidade com o Bambu Studio ainda precisa de teste no próprio fatiador.
- Abertura, exportação e operações geométricas podem bloquear a janela durante o cálculo. Trabalhe com cópias e salve antes de operações grandes. OBJ importa geometria, sem MTL.

## Verificação

Execute `python -m unittest tests test_paint` para os testes geométricos, de oclusão e persistência. Execute `python gui_test.py` para exercitar a janela com OpenGL. Em Linux sem monitor, use QT_QPA_PLATFORM=offscreen e EGL. O script `benchmark.py` requer psutil e compara as faces de um retângulo no vaso com uma referência calculada pelas normais e coordenadas. No Linux, a malha de 1.376.256 faces teve 27.594 faces esperadas e selecionadas, sem omissões nem extras nessa área. A execução do pacote Windows e a leitura no Bambu Studio ainda precisam de validação.

## Referências das correções

- No [seletor do Bambu Studio](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/TriangleSelector.cpp), foram estudados o tratamento das vizinhanças e a subdivisão de triângulos. O [pintor](https://github.com/bambulab/BambuStudio/blob/master/src/slic3r/GUI/Gizmos/GLGizmoPainterBase.cpp) usa a interseção mais próxima da câmera.
- No Blender, foram estudadas a [pintura de vértices](https://github.com/blender/blender/blob/main/source/blender/editors/sculpt_paint/mesh/paint_vertex.cc) e a [conversão de loops em regiões](https://github.com/blender/blender/blob/main/source/blender/editors/mesh/editmesh_select.cc). Aqui a pintura usa faces, e as regiões são componentes de um grafo de adjacência com as arestas dos contornos removidas.
- [Embree](https://github.com/RenderKit/embree) via embreex acelera as consultas geométricas. A renderização VTK serve para exibir o modelo. A seleção não depende dos canais RGB do monitor.

## Repositórios pesquisados

| Projeto | Aplicação |
| --- | --- |
| [VTK](https://github.com/Kitware/VTK) | Renderização OpenGL e leitores de malha |
| [Manifold](https://github.com/elalish/manifold) | Extrusão e separação de sólidos |
| [NumPy](https://github.com/numpy/numpy) e [SciPy](https://github.com/scipy/scipy) | Matrizes compactas e busca em grafos esparsos |
| [PySide](https://github.com/qtproject/pyside-pyside-setup) | Interface Qt e caminhos Bézier |
| [Blender](https://github.com/blender/blender) | Referência de seleção de regiões internas |
| [Bambu Studio](https://github.com/bambulab/BambuStudio) e [OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer) | Referência para pintura e organização dos filamentos |
| [lib3mf](https://github.com/3MFConsortium/lib3mf) | Alternativa para ampliar o suporte ao formato |
| [Clipper2](https://github.com/AngusJohnson/Clipper2) | Referência para operações em contornos |

A interface e a lógica de marcação são implementações próprias. O programa utiliza bibliotecas externas, sem incorporar código-fonte do Blender, Bambu Studio ou OrcaSlicer.
