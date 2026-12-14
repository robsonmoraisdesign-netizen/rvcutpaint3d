# RV CutPaint 3D

Editor desktop experimental de máscaras e cortes para impressão 3D. A interface usa Python 3.12 e Qt. VTK, NumPy, SciPy e Manifold executam as operações principais em código compilado. Os modelos ficam no computador.

## Abrir

No pacote portátil para Windows 10/11 x64, extraia tudo e execute **Iniciar.cmd**. O pacote inclui a pasta runtime. Use drivers com OpenGL 3.2 ou superior.

Para executar a partir do código do GitHub, instale Python 3.12 de 64 bits e use um ambiente virtual. No Windows, abra o terminal na pasta do projeto.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

No Linux, use python3.12 -m venv .venv e substitua o caminho do Python por .venv/bin/python. O iniciador portátil depende do runtime incluído no pacote e não é necessário para executar pelo código.

## Primeira pintura

1. Abra STL, OBJ ou 3MF. Para 3MF com vários itens de construção, selecione uma peça ou o conjunto. O vaso inicial permite praticar sem importar arquivos.
2. Gire com o botão direito, aproxime com a roda e desloque com o botão central. A projeção é ortográfica.
3. Crie uma camada, escolha **Elipse** e arraste segurando Shift. Repita para criar vários círculos. Clique em um filamento para recolorir o grupo inteiro. Editar cor muda o filamento em todas as camadas que o utilizam.
4. Use **Mover para…** para transferir uma marcação. A camada no topo prevalece. O quadrado junto ao nome alterna sua visibilidade. A subtração afeta só a camada atual. Alt subtrai durante pinceladas. A opção Alternar interior inverte a seleção onde houver sobreposição.
5. Na **Caneta**, clique em cada vértice. Em **Bézier**, arraste para definir a tangente. Mova os nós e as alças antes de concluir. Use Shift para mover o primeiro nó sem fechar o traçado. Enter conclui, Backspace remove um ponto e Esc cancela. O preenchimento usa a regra par-ímpar, inclusive em cruzamentos.
6. **Preencher** percorre faces ligadas por arestas até o limite de ângulo entre vizinhas. Em **Interior**, desenhe primeiro uma borda contínua com o pincel na camada ativa e clique dentro. A seleção pode escapar por falhas na borda. Ctrl+Z desfaz e Ctrl+Y refaz.
7. **Salvar projeto** guarda geometria, cores, camadas e máscaras por face em .rvp. **Exportar 3MF** grava a pintura visível. Confirme as atribuições no fatiador antes de imprimir.

## Separar o meio

Em Corte, selecione **Faixa entre duas linhas**. Desenhe uma linha da esquerda para a direita passando pelos dois limites da peça. Conclua com Enter. Faça outra linha de fora a fora. As pontas são conectadas pelo menor percurso. **Cortar e salvar STL** gera um ZIP com o recorte e o restante alinhados. Um STL pode conter vários corpos.

Use **Contorno fechado ou anel** para uma forma ou dois limites aninhados. **Duas extremidades** recorta primeiro A e depois B do restante. Gera três arquivos, incluindo o meio. Os cortes são passantes, exigem sólidos fechados e não incluem folga ou conectores. Os STL não carregam cor. O modelo de origem permanece intacto.

## Limites da versão 0.1

- As curvas viram máscaras de faces ao concluir. Os nós vetoriais concluídos e os traçados temporários de corte não são salvos no projeto.
- A seleção visível usa os pixels atingidos na tela. Aproxime detalhes densos. A opção Atravessar considera os centros projetados das faces. Em malhas grosseiras, use Refinar para quadruplicar as faces mantendo as máscaras e reiniciando o histórico. A importação refina automaticamente malhas com menos de 24 mil triângulos. A seleção por cor de identificação suporta até 16.777.214 faces. A memória disponível pode limitar o uso antes disso.
- A ferramenta Interior usa uma borda de faces pintadas. A seleção direta de loops de arestas do Blender ainda não está disponível.
- O 3MF suporta até 15 filamentos, transformação de componentes e pintura simples por triângulo. A exportação reúne o conjunto em uma malha. Não preserva mesas, perfis de impressão, suportes, texturas, modificadores ou subdivisões internas de cor. O formato .rvp é recomendado para continuar editando. A interoperabilidade com o Bambu Studio ainda precisa de teste no próprio fatiador.
- Abertura, exportação e operações geométricas podem bloquear a janela durante o cálculo. Trabalhe com cópias e salve antes de operações grandes. OBJ importa geometria, sem MTL.

## Verificação

Execute python tests.py para validar volumes, auto-interseção, conectividade, máscaras e arquivos. Execute python gui_test.py para exercitar a janela com renderização OpenGL. Em Linux sem monitor, use QT_QPA_PLATFORM=offscreen e EGL. O script benchmark.py requer psutil e mede apenas a preparação gráfica e a captura de IDs de uma malha já construída. Os testes desta primeira distribuição foram feitos no Linux.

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
