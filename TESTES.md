# Verificação de uma versão

Use Python 3.12 com as dependências de requirements.txt. Os testes de interface requerem OpenGL. Em Linux sem monitor use QT_QPA_PLATFORM=offscreen com EGL. O benchmark usa psutil, a comparação de WebAssembly usa wasmtime. Ambos são opcionais para quem só usa o aplicativo.

```sh
python -m unittest tests test_paint qa_regression
python gui_test.py
python test_ui.py
python benchmark.py
cargo test --manifest-path kernel/Cargo.toml
rustup target add wasm32-unknown-unknown
cargo build --manifest-path kernel/Cargo.toml --target wasm32-unknown-unknown --release
python test_wasm.py
```

## Roteiro manual por plataforma

- Abrir pelo atalho e pelo iniciador, verificar o ícone da janela, F1, as quatro abas, navegação por teclado e escalas de 100%, 125% e 150%.
- Desenhar com Bézier, girar a peça, clicar de novo na ferramenta ativa e cancelar uma troca de modo. Os pontos devem permanecer no lugar.
- Pintar uma faixa com dois contornos em 360°, desfazer, refazer, salvar o grupo e reabrir o RVP. Conferir o verso e os limites. Conferir o 3MF no fatiador e o alinhamento das duas ou três peças STL.
- Testar uma cópia descartável em diretório sem permissão de escrita e conferir que o original foi preservado. Comparar o uso de memória e o tempo medidos com o mesmo modelo e equipamento.

## Registro da versão 0.3

A revisão independente reproduziu a perda da cópia anterior quando a gravação era interrompida, a aceitação de marcações inválidas em camadas ocultas e a falta de validação de índices locais no 3MF. O programa passou a gravar primeiro em arquivo temporário adjacente, validar todas as marcações e verificar os índices antes do deslocamento de cada componente. O revisor repetiu os testes após os ajustes.

O protótipo em kernel classifica pontos pelo interior de um polígono com a regra par-ímpar. Os dois testes Rust e a comparação de 3.072 pontos em WebAssembly passaram. A função de produção continua em Python e NumPy. Resultados equivalentes nesse conjunto não garantem equivalência numérica em todos os contornos.

A validação automatizada foi realizada no Linux. Permanecem pendentes o ensaio manual no Windows e a importação no Bambu Studio. Os leitores de arquivos locais ainda não impõem um orçamento completo de descompressão. Antes de aceitar uploads em um serviço, planeje isolamento, cotas, validação do conteúdo e descarte de temporários.

## Registro da versão 0.4

Em Linux com QT_QPA_PLATFORM=offscreen, execute também:

```sh
python -m unittest tests test_paint test_palette qa_regression test_brush test_ui test_vectors
python gui_test.py
```

Os 32 testes e a integração gráfica passaram. A revisão de importação encontrou uma troca de cores entre recursos com índices iguais em 3MF. Agora cada recurso é resolvido pelo arquivo, pid e índice. Um conjunto de 1.120.124 faces apresentou as 12 cores na projeção de teste. Verifique índices, gradientes e avisos ao ultrapassar 15 filamentos.

No vaso, um arraste seguido de reabertura, giro e nova edição manteve a camada oculta quando solicitado. Duas confirmações sem alteração mantiveram 184.132 faces e não acrescentaram histórico. A primeira implementação refinava a malha novamente a cada confirmação. O teste de persistência cobre RVP, cores em 3MF, furos, ilhas e verso.

Para repetir o teste de Snap, use um contorno com 12 nós em torno do gargalo a 52 mm, girando o vaso. A revisão encontrou 36.864 faces na prévia. Clique no lado oposto a 54 mm e confira 49.152 faces selecionadas. Enter aplicou a região e Esc cancelou no segundo ensaio.

A edição é uma projeção ortográfica por vista. Confira em especial peças sobrepostas e regiões estreitas ao encolher uma borda. Pendente execução no Windows e no fatiador. O pacote portátil reaproveita o runtime Win64 da versão anterior.

## Versão 0.5

Em Linux com QT_QPA_PLATFORM=offscreen, execute os 43 testes e o fluxo gráfico.

```sh
python -m unittest tests test_paint test_palette qa_regression test_brush test_ui test_vectors test_storage05 test_surface_paths test_direct
python gui_test.py
```

O ensaio integrado incluiu seleção na peça, giro, arraste de nó, preservação da partição de cores, desenhos sem cor, arraste de filamento para a peça e a pasta, desfazer e reabrir RVP. Verifique também uma pasta com itens ocultos e um projeto da versão anterior. Permanecem pendentes a execução no Windows e a conferência no fatiador.

## 0.6 · 16 de dezembro de 2026

Em Linux com Qt offscreen, execute `python -m unittest discover`, `python -m unittest qa_regression`, `python gui_test.py` e `python benchmark_edit.py .`. O último requer matplotlib e aceita outro diretório de código para comparar versões. Janela de 1366 × 768, vaso com dois refinamentos, 1.376.256 faces, deslocamento de 4,539 mm no mesmo nó. Resultados de uma execução da revisão independente, sujeitos a variação.

| Operação | 0.5 | 0.6 |
| --- | ---: | ---: |
| Mediana de 24 movimentos | 4,05 ms | 1,17 ms |
| Soltar o nó | 3.522 ms | 910 ms |
| Mediana de 8 giros | 126 ms | 117 ms |
| Faces criadas ao soltar | 19.176 | 21.154 |

- Alta prioridade. Ao arrastar e trocar a cor selecionada, a versão anterior podia deixar uma faixa residual. O editor classifica as faces visíveis dos dois lados e atualiza as curvas coincidentes. No vaso, a comparação dos centroides com uma referência de 144 amostras por arco mediu 0,0000 mm² de omissão e 0,0031 mm² de excesso em 20,3149 mm² projetados. Não houve mudança no verso nem sobreposição ou lacuna nas máscaras de origem. A resolução dos triângulos ainda limita a borda.
- Alta prioridade. Refinamento e reconstrução integral travavam a edição. Agora a subdivisão é local, a estrutura de interseções é reutilizada e o arraste redesenha os arcos em movimento. O giro e a geração de novas faces ainda têm custo alto. A edição da curva permite até sete passagens, com orçamento de 65 mil faces e malha inicial abaixo de 2 milhões.
- Média prioridade. Formas sem preenchimento podiam desaparecer. Conferidos contorno sem faces, troca de ferramenta, gravação e reabertura RVP, encaixe, edição repetida por ambos os lados e desfazer. A revisão de interface exercitou os dez modos de forma. O ensaio de janela fixa evita que o pincel de teste caia fora do vaso em tela virtual pequena.
- 52 testes de descoberta e 9 de regressão passaram, além do roteiro de interface. Em um 3MF com 1.120.124 faces e 12 máscaras de origem, uma edição mudou 751 faces, com partição completa e restauração por desfazer.
- Ainda pendentes execução nativa no Windows, validação no fatiador e avaliação de junções complexas em outras malhas. A checagem do pacote cobre integridade, compilação sintática e comparação com os módulos do repositório.

## 0.7 · primeira integração nativa

Em Linux x86_64, Python 3.12 e Rust 1.86 com otimização 3. Execute a partir da raiz após compilar a biblioteca. Para repetir com NumPy, defina RVPAINT_NUMPY=1 na sessão.

```sh
python -m unittest discover
python -m unittest qa_regression
python gui_test.py
python benchmark.py
python benchmark_masks.py modelo.3mf ../checkout-0.6
```

O último argumento aponta para a versão 0.6 (15475cd7). Use apenas código local de confiança. O teste executa o módulo painting.py dessa revisão. O modelo particular de 1.120.124 faces não acompanha os fontes. Outro modelo altera a distribuição de pontos. A mediana usa seis repetições alternadas depois de aquecer os dois motores. Cada resultado é comparado com a referência.

| Seleção | Máscara 0.6 | Máscara Rust | Projeção visível 0.6 | Projeção visível 0.7 |
| --- | ---: | ---: | ---: | ---: |
| Círculo | 37,72 ms | 5,66 ms | 111,54 ms | 95,55 ms |
| Laço | 34,08 ms | 6,72 ms | 86,94 ms | 62,09 ms |
| Pincel | 340,73 ms | 10,59 ms | 344,95 ms | 25,10 ms |

As primeiras colunas classificam todos os centros projetados. As últimas usam Picker.project com filtro espacial, centros em cache e oclusão por raio. O traço sintético usa 512 pontos. As medições excluem refinamento, histórico e renderização. Resultados do Linux, sujeitos a variação.

- Quatro testes de unidade em Rust e 67 testes Python com a biblioteca ativa. Em NumPy dois testes exclusivos da biblioteca são ignorados. Roteiro gráfico e seleção no vaso com 1.376.256 faces em ambos os modos, 27.594 faces selecionadas sem omissões nem extras.
- A revisão independente comparou 599.880 classificações em cada motor com aritmética inteira. Corrigida a perda de tangências do pincel com distância exata ou coordenadas decimais. Raios inválidos são recusados. test_native.py cobre estes casos, buffers não contíguos, lotes, validação de dimensões e alternativa automática.
- O pacote Win64 inclui paintcut_geometry.dll compilada para x86_64-pc-windows-gnu. Conferidos o formato, os símbolos e a integridade do ZIP. Abertura nativa no Windows e testes no fatiador pendentes. Use arquivos de origem confiável, pois descompactação e expansão de componentes muito grandes ainda podem consumir memória excessiva.

## 0.8 · superfície e cortes

Compilar com Cargo em release antes de testar. Resultados em Linux, Python 3.12, Rust 1.88, Qt offscreen e VTK 9.5.2.

- `cargo test --manifest-path kernel/Cargo.toml` passou em 5 testes.
- `python -m unittest discover` passou em 68 testes e `python -m unittest qa_regression` em outros 9. O revisor independente repetiu 9 casos da integração, já incluídos na contagem de descoberta.
- `python gui_test.py` e `python gui_cut_test.py` passaram. Verificações incluem anel reimportado de 3MF com área de 32 mm², fronteira movida entre duas cores, arco visível em esfera, rejeição de coordenadas inválidas, preservação do verso e grupos, recorte em cubo de 10 mm com profundidade 2 mm e volumes de 200 e 800 mm³, isolamento e cancelamento da prévia.
- Riscos observados na 0.7 incluíam seleção e vetor divergindo sem faces válidas, arco parcialmente oculto pela superfície e acesso limitado a formas no corte inicial. A 0.8 rejeita edições sem região resolvida, tolera arcos rasos entre nós visíveis e começa em contorno fechado. A faixa entre duas linhas continua restrita a traços abertos.
- Em uma sequência de dez círculos deslocados em 0,1 mm, o arredondamento de coordenadas causou uma inversão de triângulo. Ajustada a tolerância de encaixe. No reteste as dez operações passaram com duas faces por aresta. A malha cresceu, portanto projetos longos ainda precisam de otimização.

### Edição de uma borda do vaso

Uma execução de `python benchmark_edit.py .` por versão em 1366 × 768. Mesmo deslocamento de 4,539 mm. Mediana do arraste em 24 eventos. O tempo de soltar inclui atualização da janela. A medição é local e varia com CPU e renderização.

| Faces iniciais | Versão | Arraste por evento | Soltar | Novas faces |
| ---: | --- | ---: | ---: | ---: |
| 86.016 | 0.7 | 1,17 ms | 124,83 ms | 27.666 |
| 86.016 | 0.8 | 1,25 ms | 83,66 ms | 1.340 |
| 1.376.256 | 0.7 | 1,31 ms | 1.119,78 ms | 21.154 |
| 1.376.256 | 0.8 | 1,24 ms | 1.007,96 ms | 3.088 |

Na 0.8, a soma das áreas projetadas selecionadas e a referência por centroides deram 20,3376 mm² nas duas malhas. Nenhum centro indevido ou ausente, nenhuma face traseira pintada e nenhuma face com propriedade de cor duplicada ou ausente. Esse ensaio não garante erro zero para outras curvas. A edição grande ainda bloqueia a janela ao soltar. A mediana da seleção no modelo grande passou de 12,82 para 14,79 ms.

Pendências incluem execução nativa no Windows, teste no Bambu Studio, validação em alta densidade, conectores, folgas e edição persistente de sólidos. A superfície de trabalho ainda acumula subdivisões. O Snap de caneta em 360 graus continua usando caminhos na malha.

## 0.9 · pincel, desenho e corte

No Linux com Qt offscreen, execute também `python -m unittest test_qa09 test_stroke09`. Testes adicionais de interface em `python gui_test.py` e `python gui_cut_test.py`.

- Alta prioridade. O botão Cancelar alterava a altura da vista em 15 pixels e o centro em 7,5 pixels. A linha agora fica reservada. O teste verifica a projeção durante o gesto em pintura e corte.
- Alta prioridade. Após arrastar um nó de pincel no cubo, 291 de 6.683 centros válidos divergiam da curva. Guardar o traçado e classificar pela silhueta eliminou as diferenças nesse ensaio. O revisor independente confirmou o teste. Depois de uma falha na sétima passagem paralela, o implementador repetiu os dez traços com o ajuste subpixel. A cota do revisor impediu a última repetição independente.
- O teste do vaso usa um pincel de 4 mm, verifica o contato no centro do traço e ausência de tinta no verso. O teste de exportação verifica quantidade de peças e tamanho de cada STL nos quatro modos. O teste Qt confirma a soma dos volumes no cubo e o retorno à pintura.
- Usar modelos de confiança. Não foi concluída a auditoria do consumo agregado de memória de arquivos compactados com componentes repetidos. Windows e a abertura no fatiador ainda precisam de validação.

## 0.10 · navegação e mesas

- Alta prioridade. A 0.9 bloqueava giro e troca de câmera após o primeiro ponto. O teste independente agora gira entre os nós, desloca e aproxima a vista, traça a segunda linha e verifica a partição do volume em aproximadamente 300 e 700 mm³. No corte por cor a profundidade de 2 mm produz 200 e 800 mm³ mesmo após giro.
- O revisor repetiu a aplicação, desfazer, refazer, salvar, abrir o RVP e pintar novamente. Conferiu os 3MF de duas mesas no leitor local e a presença dos STL. No vaso frontal foram gerados quatro grupos em quatro mesas. A prévia foi testada com até 15 peças.
- Linux com Qt offscreen, Python 3.12 e a biblioteca Rust da 0.8. Execute `python -m unittest discover`, `python -m unittest qa_regression`, `python gui_test.py` e `python gui_cut_test.py`. Windows e fatiadores externos pendentes. Use arquivos de confiança e confira a área útil da impressora.
