# RV PaintCut 3D 0.13

Editor desktop experimental de máscaras e cortes para impressão 3D. A interface usa Python 3.12 e Qt. VTK, NumPy, SciPy e Manifold executam as operações principais em código compilado. Os modelos ficam no computador.

## Pintura direta na superfície

Escolha a cor e o diâmetro do pincel. A prévia acompanha a silhueta visível, inclusive os furos. Solte para aplicar. O programa calcula as bordas automaticamente a partir do traço. A visualização suaviza a iluminação das superfícies curvas e preserva quinas a partir de 35 graus. A suavização de iluminação só afeta a tela.

O recorte dos contornos projetados usa o núcleo Rust quando disponível. A alternativa subdivide a região do traço e compartilha as interseções entre triângulos adjacentes. Ctrl+Z desfaz a pintura e a subdivisão juntas. O resultado aplicado ainda depende da triangulação de trabalho. Malhas com 2 milhões de faces ou mais exigem o núcleo Rust para esse refinamento. Caneta e Bézier com Snap 3D seguem as arestas da peça.

Testes adicionais com `python -m unittest test_definition`, `python gui_definition_test.py` e `python gui_canvas_test.py`.

## Prévia integrada na 0.11

Na lateral de Pintura, escolha **Cortar região pintada**. Clique na região, ajuste a profundidade e use **Pré-visualizar corte**. A prévia ocupa a área central da janela. Clique em uma peça para destacá-la e localizar seu filamento na lateral. Clique no fundo para ver o conjunto.

**Esc** ou **Voltar sem aplicar** preserva o desenho e as mesas anteriores. **Exportar STL (.zip)** mantém a prévia aberta. Para atualizar as mesas, use **Aplicar ao projeto**. A separação continua baseada na projeção da vista. Confira o verso antes de aplicar.

Para testar o fluxo integrado, execute `python gui_preview_test.py`.

## Cortes e mesas por filamento

1. Em **Corte**, posicione a peça e clique em **Separar cores visíveis** para dividir automaticamente. Para definir uma profundidade em milímetros, use **Região por cor** e clique na peça, ou desenhe os limites com uma das ferramentas manuais.
2. Gire com o botão direito, desloque com o botão central e use a roda para aproximar. O plano acompanha o primeiro clique do desenho, inclusive ao traçar o segundo limite. Use **Limpar** para redefinir a direção. Em **Região por cor**, um novo clique substitui a seleção pela nova vista.
3. Confira a **Vista explodida** na prévia e indique o filamento de cada peça. **Aplicar ao projeto** guarda o último conjunto e substitui o anterior. Ctrl+Z desfaz a troca. O modelo de pintura permanece acessível. Novas pinturas não recalculam os cortes já aplicados.
4. Alterne entre **Montagem**, **Todas as mesas** e cada mesa. **Editar cores das peças** reorganiza os grupos após aplicar. Ctrl+S salva as peças alinhadas e os filamentos no RVP. Depois de reabrir, entre em Corte e escolha uma vista na lista inferior.
5. **Exportar mesas (.zip)** grava um 3MF por filamento e os STL alinhados na pasta Montagem. As grades têm tamanho variável. As peças são distribuídas em linha sobre Z zero, sem rotação automática nem verificação do tamanho da impressora. Confira a disposição no fatiador.

Na separação automática, sólidos independentes de uma só cor mantêm sua forma. Para um corpo pintado, a cor da superfície não define o interior. A projeção atravessa a peça pela vista escolhida e a maior região visível recebe o volume restante. Cores só no verso podem ficar de fora. Confira o resultado antes de aplicar. Limites de 2 milhões de faces, 512 corpos e 250 mil faces visíveis por corpo com várias cores. Cada filamento pode reunir vários corpos na mesma mesa.

## Pincel e corte na 0.9

- Pinte com **Refinar bordas** ligado. Um clique cria um disco. O arraste une os trechos com pontas redondas e preserva furos. Quando a borda atinge a peça inteira ao longo do traço, a ferramenta guarda o contorno projetado para editar em **Selecionar**. O recorte usa a biblioteca Rust 0.8 já incluída. Traços antigos continuam como foram salvos.
- A área de desenho mantém a escala entre pressionar e soltar. Em um modelo de uma cor, o editor procura uma cor contrastante na paleta.
- Em **Corte**, escolha **Região por cor**, **Contorno fechado ou anel**, **Faixa entre duas linhas** ou **Duas extremidades**. Use as ferramentas do próprio painel. A área verde indica a projeção. Clique em **Pré-visualizar corte** para verificar o volume real antes de exportar. Em uma peça monocromática, ao clicar na cor com profundidade zero, o programa sugere metade da espessura total da vista. Ajuste o valor se necessário.
- A referência para a continuidade do gesto foi o [controle de espaçamento no Blender](https://github.com/blender/blender/blob/main/source/blender/editors/sculpt_paint/paint_stroke.cc). O [Bambu Studio](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/TriangleSelector.cpp) e o [OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer/blob/main/src/libslic3r/TriangleSelector.cpp) testam interseções com cápsulas. Aqui a união de cápsulas é feita na projeção e recortada na superfície.

## Superfície e prévia

- **Plano** com **Refinar bordas** ligado usa o núcleo Rust 0.8 para inserir a polilinha do desenho na superfície. As arestas atingidas recebem pontos compartilhados. Os triângulos recortados herdam grupos e cores antes de receber o novo preenchimento. O arquivo original permanece intacto. A triangulação de trabalho muda e é salva no RVP e no 3MF. Ctrl+Z desfaz a edição.
- Em **Corte**, o modo inicial aceita formas fechadas, caneta, Bézier e laço. **Região por cor** projeta o conjunto conectado da cor clicada voltado para a câmera. Escolha a direção antes de clicar e gire para conferir. A projeção pode incluir partes ocultas da mesma região e atingir outros volumes alinhados. Use **Limpar** para redefinir o plano. Até 250 mil faces frontais por região.
- **Profundidade** igual a zero atravessa o modelo. Um valor em milímetros define o fundo plano a partir do ponto mais frontal da região por cor ou do modelo para cortes desenhados. A extração é pela direção da câmera e pode atravessar paredes finas.
- **Pré-visualizar corte** mostra os sólidos reais. Gire com o botão direito, escolha uma peça pelo nome e volume, alterne a transparência ou pressione Esc para ajustar o desenho. **Exportar peças (.zip)** salva STL alinhados. O RVP guarda apenas os cortes aplicados.

## Primeira pintura

1. Pressione **Ctrl+O** para abrir um modelo ou use o vaso de demonstração. Selecione **Elipse** e uma cor na lista. Para criar uma cor, clique em **Adicionar**.
2. No painel sobre a vista, escolha **Círculo por centro e raio**, **Plano** e **Um contorno**. Deixe **Sem preenchimento** e **Atravessar o modelo** desmarcados. Arraste do centro do círculo até a borda e solte para pintar.
3. Repita em outros pontos. Em **Geometrias**, crie uma pasta e arraste os desenhos para dentro. Solte uma amostra de cor sobre a pasta para recolorir todos juntos.
4. Pressione **Ctrl+S** para salvar o projeto. **F1** abre o guia local. Nele, **Ctrl+Tab** alterna as abas e **Esc** volta ao editor.

## Painel de desenho

Arraste o título do painel para afastá-lo do desenho. Um clique no botão da direita ou um duplo clique no título recolhe ou expande as opções. Pelo teclado, leve o foco ao botão com **Tab** e pressione **Espaço**. Algumas escolhas ficam bloqueadas até concluir ou cancelar o traçado.

| Opção | Como usar |
| --- | --- |
| **Plano** | Desenhe na projeção da vista inicial. **Distância** desloca o plano em milímetros em relação ao centro do modelo. **Atravessar o modelo** inclui faces ocultas. |
| **Snap na face** | Comece sobre o modelo. Na Caneta e na Bézier, os pontos ficam presos à superfície e o caminho segue a malha. Pincel e laço exigem contato. Nas formas, inicie sobre a peça e arraste até o tamanho desejado. O contorno é projetado e pode ultrapassar a silhueta. |
| **Snap em nós existentes** | Aproxime o cursor de um nó visível de outra geometria para encaixar o ponto, inclusive ao usar **Selecionar**. O alcance é de 9 pixels. Desative para trabalhar com nós próximos sem encaixe. |
| **Sem preenchimento** | Guarde o contorno em amarelo. Em Plano, uma forma simples sem preenchimento pode ficar até fora da peça. Sem faces no interior, o desenho fica apenas no RVP. Para colorir depois, arraste uma cor da lista até a geometria. |

### Formas geométricas

- Em **Elipse**, arraste entre cantos opostos da caixa ou a partir do centro. Para um círculo, escolha **Círculo por centro e raio** e arraste do centro até a borda, ou **Círculo por diâmetro** e arraste de uma borda até a oposta.
- Em **Retângulo**, escolha dois cantos ou desenhe pelo centro. A lista também inclui **Quadrado**, **Retângulo arredondado**, **Rasgo / cápsula** e **Polígono regular**. No polígono, ajuste **Lados** de 3 a 128 (inicialmente 6) e arraste do centro até o primeiro vértice.
- Segure **Shift** ao arrastar a caixa de uma elipse ou de um retângulo para igualar largura e altura.

## Máscaras de superfície e geometrias

Use **Selecionar**, a seta no topo da barra esquerda, para editar o modelo. Cada filamento usado na malha original recebe uma máscara com as fronteiras de cor em 3D. A extração inclui o verso. Em uma peça fechada de uma única cor não há transição para traçar.

- Clique na peça para sincronizar a geometria, a lista e a roda HSV. Com a seta, clicar na lista escolhe a geometria visível mais alta daquela cor. Com uma ferramenta de desenho, a lista escolhe a cor do próximo traço. Ajustar a roda ou o campo HEX muda o filamento onde ele é usado. Para ajustar pelo teclado, use Tab até a roda. As setas laterais mudam o matiz, as verticais mudam o brilho e Shift com as verticais altera a saturação. Enter confirma e Esc cancela.
- Arraste um nó na superfície ou ajuste as alças. Shift ao arrastar um nó cria alças. Duplo clique no segmento insere um nó e Delete remove o selecionado. Gire com o botão direito e aproxime para ver nós muito próximos. Soltar aplica a edição. Ctrl+Z desfaz.
- Cada desenho aditivo cria uma geometria. Arraste uma cor da lista para a máscara, para um item da árvore ou para uma pasta. Soltar em uma região original preenche a área conectada daquela cor. Atribuir uma cor à pasta preserva a visibilidade de cada filho.
- Em **Geometrias**, crie pastas e arraste itens entre elas ou para **Sem pasta**. As pastas são de um nível e não mudam a ordem de pintura. Para ajustar a ordem, selecione o item e use as setas na aba **Opções**. Excluir uma pasta conserva seus desenhos.
- Salve um **RVP** para preservar nós, alças, pastas e máscaras. Exporte em **3MF** para levar as cores por face ao fatiador. O projeto antigo mantém as curvas de projeção 0.4 como dados legados. Para editar em 3D, selecione as máscaras de origem ou crie uma nova geometria.

## Motor de máscaras em Rust

Na versão portátil extraia a pasta inteira e execute Iniciar.cmd. Confira **Máscaras em Rust** no rodapé. O editor carrega a biblioteca local, verifica sua versão e faz uma seleção de teste. Se ela estiver ausente ou incompatível, aparece **Máscaras em NumPy** e a edição continua. Para diagnóstico, defina RVPAINT_NUMPY=1 antes de iniciar.

O pincel e a classificação de contornos projetados, incluindo o laço, as formas e regiões varridas na edição de nós, usam o núcleo Rust. Ele divide os pontos em faixas de altura e examina apenas as faixas alcançadas por cada segmento. Formas de até oito pontos usam cálculo direto. A comunicação com o aplicativo usa lotes de até 131.072 pontos. A interface Qt, a visibilidade, a seleção por conectividade, o corte e os formatos continuam na arquitetura da 0.6. A separação entre geometria, pintura e interface foi inspirada na organização do [TextureCraft](https://github.com/storytold/texturecraft/blob/main/Cargo.toml).

Para compilar a partir dos fontes, instale as dependências Python de requirements.txt e uma ferramenta Rust com Cargo. Na raiz do repositório execute

```sh
cargo test --manifest-path kernel/Cargo.toml
cargo build --release --manifest-path kernel/Cargo.toml
python main.py
```

O aplicativo procura primeiro a biblioteca ao lado de main.py e depois em kernel/target/release. Não copie DLLs de origem desconhecida. Para comparar os tempos, consulte [TESTES.md](TESTES.md).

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

**Para guardar uma seleção**, selecione a geometria em **Geometrias** e use **Grupos → Salvar grupo**. Dê um nome ao conjunto e salve o projeto RVP. O grupo é uma cópia independente da máscara da camada. Para reutilizá-lo, escolha a operação em **Opções** e use **Grupos → Aplicar**.

**Para inverter a região**, escolha se quer mudar o próximo desenho ou uma máscara pronta. A opção Inverter usa o complemento do próximo desenho em toda a malha, inclusive no verso. Inverter máscara da camada troca o que está pintado e o que está vazio na camada ativa.

## Separar o meio

Em Corte, selecione **Faixa entre duas linhas**. Desenhe uma linha da esquerda para a direita passando pelos dois limites da peça. Conclua com Enter. Faça outra linha de fora a fora. As pontas são conectadas pelo menor percurso. **Exportar peças (.zip)** gera um ZIP com o recorte e o restante alinhados. Um STL pode conter vários corpos.

Use **Contorno fechado ou anel** para uma forma ou dois limites aninhados. **Duas extremidades** recorta primeiro A e depois B do restante. Gera três arquivos, incluindo o meio. Os cortes exigem sólidos fechados e não incluem folga ou conectores. Os STL não carregam cor. O modelo de origem permanece intacto.

## Limites da versão 0.10

- Os nós são coordenadas 3D. A forma pintada é uma aproximação por faces. Ao mover um nó, a área varrida é projetada na superfície visível, com refinamento localizado. Para uma dobra ou um trecho oculto, gire a peça e faça outra edição. Em superfícies muito próximas, confira o lado atingido.
- A borda entre máscaras originais transfere faces e recalcula a máscara vizinha. As duas cores importadas recebem a mesma curva. Em desenhos separados, encaixe os dois extremos do trecho nos mesmos nós para compartilhar a borda. Sobrepor áreas sem coincidir os nós mantém os desenhos independentes. Projetos 0.5 com contornos já divergentes podem exigir nova importação do 3MF original. Uma curva simplificada pode diferir da borda exata por alguns triângulos. Junções com vários caminhos podem ficar abertas. Em pinceladas que saem da silhueta, inversões e pintura através da peça, o editor pode reconstruir a curva pela borda da máscara. Os nós podem diferir dos pontos de entrada.
- Há limite de 500 mil nós por projeto e 15 filamentos. Use modelos de confiança. O carregamento e a edição de malhas densas podem demorar. A interface de edição está disponível no desktop.
- O modo Plano seleciona pelos centros projetados dos triângulos e verifica a primeira interseção de cada raio com Embree. O refinamento opcional subdivide a malha junto à projeção da borda, inclusive no verso, preservando as máscaras. O recorte vetorial em Rust usa triangulação de Delaunay com restrições (Spade), até 150 mil segmentos e 220 mil triângulos de substituição por operação. Sem a biblioteca Rust 0.8, a subdivisão aproximada só está disponível abaixo de 2 milhões de faces. Edições sucessivas podem acumular triângulos. Se a precisão da malha não comportar a divisão, mova levemente o traço. O pincel aceita até 30 mil amostras. Se houver colisão numérica, pode ajustar o raio em até 0,035 pixel, limitado a 0,1%. Sem Rust, o pincel usa até 12 passagens e 160 mil faces novas. Nas canetas, o Snap segue as arestas. Desfazer reverte a pintura e esse refinamento juntos.
- Nas ferramentas Caneta e Bézier, o Snap na face usa pontos de contato reais e aproxima as curvas com caminhos pelas arestas. Em malhas muito grosseiras, refine antes. Um contorno escolhe o lado de menor área. Se essa seleção atingir 20% das faces ou mais, sem inversão, revise o dourado, clique no outro lado se necessário e confirme com Enter. Dois contornos exigem limites separáveis. Malhas abertas, junções não manifold ou caminhos sobrepostos podem impedir a seleção. O desenho do plano e o Snap permitem girar durante a pintura. O modo de corte permite girar a câmera e encaixar em nós existentes. O preenchimento por região usa a face clicada.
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
