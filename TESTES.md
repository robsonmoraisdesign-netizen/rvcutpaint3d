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
