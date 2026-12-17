"""Guia local do RV PaintCut 3D, disponível sem rede."""

from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
)

# O & define o atalho Alt da aba. As descrições são texto simples.
_PAGES = (
    (
        "&Pintura",
        "Escolha uma cor e desenhe na peça",
        (
            (
                "Motor de máscaras",
                "O rodapé indica o motor do pincel e dos contornos projetados. Se a biblioteca Rust estiver ausente ou incompatível, o programa usa NumPy automaticamente. Os projetos usam o mesmo formato.",
            ),
            (
                "1. Escolha o filamento",
                "Ative uma ferramenta de desenho e clique na cor da lista. A roda e o campo HEX alteram a cor em todos os locais que usam o filamento. Para criar outra cor, use Adicionar.",
            ),
            (
                "2. Ajuste o painel de desenho",
                "Arraste o título para liberar a área que quer pintar. Clique duas vezes no título para recolher ou reabrir o painel. Use Plano para projetar. Com Snap na face, comece sobre a peça. As formas ainda são projetadas.",
            ),
            (
                "3. Desenhe a máscara",
                "Arraste com o pincel, laço ou uma forma e solte para aplicar a cor. Na Caneta e na Bézier, feche no primeiro ponto ou com Enter. Ative Sem preenchimento para guardar só o contorno.",
            ),
            (
                "Formas geométricas",
                "Em Elipse, escolha o círculo por raio ou diâmetro. Em Retângulo, escolha Polígono regular, ajuste Lados (3 a 128) e arraste do centro até o primeiro vértice.",
            ),
            (
                "Colorir vários desenhos juntos",
                "Em Geometrias, crie uma pasta, arraste os desenhos para dentro e solte uma cor da lista sobre a pasta. Excluir a pasta preserva os desenhos.",
            ),
        ),
        "Se a pintura não aparecer, confira a visibilidade e a ordem das camadas. A de cima tem prioridade.",
    ),
    (
        "C&ontornos",
        "Pinte a faixa entre a manga e a luva",
        (
            (
                "1. Fixe os pontos na peça",
                "Escolha Caneta ou Bézier, a cor, Snap na face e Dois contornos. Clique na superfície junto à manga. Com a Bézier, arraste ao criar um ponto para curvar o traço.",
            ),
            (
                "2. Contorne o braço",
                "Gire com o botão direito, continue o desenho e feche no primeiro ponto ou com Enter. Repita junto à luva na mesma malha. A faixa recebe a cor ao fechar o segundo limite.",
            ),
            (
                "3. Corrija a borda",
                "Com Selecionar, clique na peça e arraste um nó ou uma alça. Shift ao arrastar um nó cria alças. Clique duas vezes no segmento para inserir um nó. Delete remove o nó selecionado.",
            ),
            (
                "Snap em nós existentes",
                "Ao desenhar ou usar Selecionar, aproxime o ponto de um nó visível de outra geometria. Desative a opção para posicionar pontos próximos sem encaixe.",
            ),
            (
                "Para pintar só a frente",
                "Use Plano e Entre duas linhas. Desative Atravessar o modelo. Com a caneta, trace duas linhas abertas e pressione Enter após cada uma. A projeção segue a vista inicial.",
            ),
        ),
        "Inverter inclui as faces fora do desenho, inclusive as do verso. Para guardar a seleção da camada, use Grupos → Salvar grupo e salve o projeto .rvp.",
    ),
    (
        "Co&rte",
        "Separe uma peça em arquivos STL",
        (
            (
                "Prepare a vista",
                "Use uma malha fechada. Gire a peça antes de começar. A rotação fica bloqueada durante o corte, com profundidade opcional. Em Região por cor, clique na peça para projetar a área conectada. Confira o resultado na prévia.",
            ),
            (
                "Faixa entre duas linhas",
                "Com a caneta, desenhe duas linhas abertas, começando e terminando fora da peça. Pressione Enter após cada linha para separar a faixa do restante.",
            ),
            (
                "Contorno fechado ou anel",
                "Desenhe um limite fechado para extrair uma região. Para recortar um anel, acrescente um segundo limite dentro do primeiro.",
            ),
            (
                "Duas extremidades",
                "Cubra cada ponta com uma forma fechada. O resultado inclui as duas extremidades e o meio em três arquivos.",
            ),
        ),
        "Clique em Pré-visualizar corte. Confira cada sólido e escolha Exportar peças (.zip). Esc volta ao desenho. O ZIP contém as peças alinhadas, sem cores. Salve a pintura em .rvp para editar depois.",
    ),
    (
        "&Navegação",
        "Atalhos no editor",
        (
            (
                "Botão direito · Roda · Botão central",
                "Arraste com o direito para girar. Role para aproximar ou afastar. Arraste com o botão central para deslocar a vista.",
            ),
            (
                "Enter · Backspace · Esc",
                "Enter conclui a linha ou o contorno. Backspace remove o último ponto. Esc cancela o traçado atual. Para apagar todos os contornos de corte, use Limpar.",
            ),
            (
                "Shift + arrastar · Ctrl + clique",
                "Com a caneta, segure Shift ao mover o primeiro ponto para evitar fechar a forma. Use Ctrl ao clicar para criar um ponto sobre outro.",
            ),
            (
                "Ctrl + Z · Ctrl + Y",
                "Desfaça ou refaça uma alteração. Durante o desenho, Ctrl + Z volta um ponto ou um contorno pendente.",
            ),
            (
                "Roda de cores pelo teclado",
                "Use Tab para chegar à roda. ← e → mudam o matiz. ↑ e ↓ ajustam o brilho. Com Shift, ↑ e ↓ ajustam a saturação. Enter aplica a cor e Esc cancela.",
            ),
            (
                "Ctrl + O · Ctrl + S",
                "Abra um modelo ou projeto e salve o trabalho em .rvp. Para enviar a pintura visível ao fatiador, exporte em 3MF.",
            ),
        ),
        "Salve o RVP para continuar editando as curvas. O 3MF leva a pintura por faces.",
    ),
)

_THEME = """
QDialog#rvHelp, QDialog#rvHelp QLabel {background:#171524; color:#FAF9FF;}
QDialog#rvHelp QLabel#guideTitle {font-size:15pt;font-weight:bold;}
QDialog#rvHelp QLabel#guideHint {color:#D0CBE6;}
QDialog#rvHelp QTabWidget::pane {border:1px solid #57526D; border-radius:8px; background:#242135;}
QDialog#rvHelp QTabBar {background:#171524;}
QDialog#rvHelp QTabBar::tab {
    color:#DED9F1; background:#2C283F; padding:8px 15px; margin-right:4px;
    border:2px solid transparent; border-top-left-radius:6px; border-top-right-radius:6px;
}
QDialog#rvHelp QTabBar::tab:hover {background:#494060;}
QDialog#rvHelp QTabBar::tab:selected {background:#BDA3FF; color:#191329; font-weight:bold;}
QDialog#rvHelp QTabBar::tab:selected:focus {border-color:#39275F;}
QDialog#rvHelp QTextBrowser {
    color:#F4F1FF; background:#242135; border:2px solid transparent;
    padding:4px 12px; border-radius:8px; selection-background-color:#6940BC;
    selection-color:#FFFFFF;
}
QDialog#rvHelp QTextBrowser:focus {border-color:#C5ABFF;}
QDialog#rvHelp QPushButton {background:#7035E8; color:white; font-weight:bold;
    padding:7px 22px; border-radius:7px; border:2px solid transparent;}
QDialog#rvHelp QPushButton:hover {background:#5F2ACF;}
QDialog#rvHelp QPushButton:focus {border-color:#F3EDFF;}
"""


def _build_help(parent):
    dialog = QDialog(parent)
    dialog.setObjectName("rvHelp")
    dialog.setWindowTitle("Guia rápido • RV PaintCut 3D 0.6")
    dialog.setStyleSheet(_THEME)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(20, 16, 20, 16)
    layout.setSpacing(12)
    title = QLabel("Guia rápido")
    title.setObjectName("guideTitle")
    layout.addWidget(title)
    tabs = QTabWidget()
    tabs.setAccessibleName("Assuntos do guia rápido")
    tabs.setUsesScrollButtons(True)
    tabs.setElideMode(Qt.ElideNone)
    layout.addWidget(tabs, 1)
    for tab, heading, rows, tip in _PAGES:
        view = QTextBrowser()
        view.setAccessibleName(tab.replace("&", "") + " — " + heading)
        view.setOpenLinks(False)
        view.setOpenExternalLinks(False)
        view.setTabChangesFocus(True)
        view.setFocusPolicy(Qt.StrongFocus)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        view.document().setDefaultStyleSheet(
            "h2 {font-size:128%; margin:10px 0 13px; color:#FFFFFF;}"
            "p {margin:0 0 11px; line-height:126%;}"
            "b {color:#CDB8FF;}"
        )
        html = f"<h2>{escape(heading)}</h2>"
        for key, description in rows:
            html += f"<p><b>{escape(key)}</b><br>{escape(description)}</p>"
        view.setHtml(html + f"<p><b>Dica</b> &nbsp;{escape(tip)}</p>")
        tabs.addTab(view, tab)

    footer = QHBoxLayout()
    hint = QLabel("Ctrl + Tab alterna as abas. Esc fecha o guia.")
    hint.setObjectName("guideHint")
    hint.setWordWrap(True)
    footer.addWidget(hint, 1)
    close = QPushButton("&Fechar")
    close.setDefault(True)
    close.setAccessibleName("Fechar o guia rápido")
    close.clicked.connect(dialog.accept)
    footer.addWidget(close)
    layout.addLayout(footer)
    screen = dialog.screen().availableGeometry()
    dialog.resize(
        min(770, int(screen.width() * 0.9)), min(620, int(screen.height() * 0.9))
    )
    tabs.tabBar().setFocus(Qt.OtherFocusReason)
    return dialog


def show_help(parent=None):
    """Abre o guia modal e devolve o foco à janela do editor ao fechar."""
    dialog = _build_help(parent)
    try:
        return dialog.exec()
    finally:
        dialog.deleteLater()
