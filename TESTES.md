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
