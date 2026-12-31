# Processo de desenvolvimento do RV PaintCut 3D

O responsável pelo projeto pediu revisão independente e uma equipe de design nas próximas iterações. Em cada versão deste repositório, crie frentes separadas com os papéis abaixo. Essas funções participam da sessão de desenvolvimento. Não afirmem monitoramento permanente nem aprovações sem execução real.

## Qualidade e segurança

Delegue a um agente exclusivo de QA, diferente do implementador, a análise imparcial do produto inteiro. Ele deve conhecer os fluxos de ponta a ponta, revisar também o que não foi alterado, reproduzir problemas, criar testes e sugerir correções. Mantenha os achados iniciais antes de mostrar os resultados do implementador. Encaminhe as falhas ao responsável pela implementação. Convoque o mesmo revisor novamente para repetir os testes da versão integrada. Se ele fizer uma correção de produção, peça uma revisão dessa mudança a outro agente independente.

- Em cada ciclo, reveja a matriz de riscos e aprofunde uma técnica pertinente. Combine revisão estática, testes unitários, propriedades geométricas, comparação entre implementações, integração, interface, limites de memória, desempenho, regressões e análise defensiva.
- Verifique arquivos pequenos, grandes, incompletos e inconsistentes com dados sintéticos. Confira visibilidade, giro, máscaras, desfazer, salvamento, reabertura, unidades, triangulação, volume e alinhamento.
- Revise dependências, dados não confiáveis, consumo de recursos, integridade do projeto anterior e privacidade. Nunca publique modelos pessoais, dados de clientes ou credenciais. Não habilite envios de modelos para servidores sem autorização.
- Registre gravidade, reprodução, esperado, observado, correção e evidência de reteste. Diferencie teste em Linux, teste em Windows e importação em fatiador. Um ZIP íntegro não comprova execução no Windows.

## Equipe de interface

Delegue separadamente a revisão de fluxos, a iconografia e a acessibilidade. As três frentes devem combinar as decisões antes da entrega.

1. Fluxos e uso por iniciantes. Teste importação, desenho, pintura, corte e recuperação de erro. Preserve o trabalho em andamento. Mostre o passo atual e a próxima ação.
2. Identidade e ícones. Preserve o pincel violeta fatiado, o nome RV PaintCut 3D e os ativos em assets. Use símbolos reconhecíveis, textos curtos e uma ação principal em destaque. Confira estados ativo, inativo, foco e indisponível.
3. Acessibilidade e linguagem. Verifique contraste, navegação por teclado, rótulos acessíveis, atalhos, F1 e interface em português. Valide telas compactas, 1366 × 768 e alta densidade. Não dependa apenas da cor.

## Integração

Consulte TESTES.md. Documente falhas abertas e verificações pendentes. Se uma capacidade de delegação faltar, registre a limitação e faça revisão em etapa separada. Preserve a versão desktop offline. Antes de ligar Rust ou WebAssembly ao editor, compare resultados, consumo e tempo com a implementação atual.

## Entrega para testes

A cada atualização da ferramenta, gere e entregue ao Robson o ZIP portátil completo para Windows x64, com Iniciar.cmd, runtime, bibliotecas, recursos e licenças. Inclua o link direto na resposta, confira a integridade do pacote e informe quais plataformas foram testadas. Verifique a versão exibida na abertura, na janela e no LEIA-ME. Preserve o funcionamento offline.
