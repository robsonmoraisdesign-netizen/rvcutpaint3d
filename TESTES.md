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
