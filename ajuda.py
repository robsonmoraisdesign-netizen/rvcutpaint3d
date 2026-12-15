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
        "Pinte vários detalhes com uma só cor",
        (
            (
                "Escolha a camada e o filamento",
                "Crie uma camada para os detalhes. Escolha a cor e desenhe várias formas na mesma camada. A lista escolhe a próxima cor. Use Recolorir camada para recolorir as marcas de uma camada comum.",
            ),
            (
                "Editar uma borda como curva",
                "Enquadre a região e clique em Vetorizar cor ou Vetorizar cores visíveis. Para voltar, dê dois cliques na camada vetorial. Arraste os nós e alças. Shift ao arrastar cria alças, clique duplo na linha insere um nó e Delete o remove. Salve em RVP. A projeção vale para o que aparece nessa vista. Cada edição calcula a diferença com o contorno inicial e, ao encolher, usa a cor vizinha visível mais próxima.",
            ),
            (
                "Pincel, laço e formas",
                "Arraste e solte para aplicar a cor. Com a elipse ou o retângulo, segure Shift para desenhar um círculo ou quadrado. Com o pincel, segure Alt até soltar para apagar na camada ativa.",
            ),
            (
                "Preencher ou Interior",
                "Preencher segue faces vizinhas da mesma cor até o limite de ângulo. Para usar Interior, desenhe uma borda contínua com o pincel na camada ativa e clique dentro dela.",
            ),
            (
                "Reutilize uma seleção",
                "Na aba Grupos, salve a máscara da camada com um nome. Selecione outra camada e aplique o grupo. Salve o projeto .rvp para manter os grupos.",
            ),
        ),
        "Se a cor não aparecer, verifique a visibilidade e a ordem das camadas. A camada de cima tem prioridade.",
    ),
    (
        "C&ontornos",
        "Pinte a faixa entre a manga e a luva",
        (
            (
                "1. Fixe os pontos na peça",
                "Escolha a cor, ative Caneta ou Bézier e selecione Snap na face e Dois contornos. Na Bézier, arraste ao criar um ponto para ajustar a curva.",
            ),
            (
                "2. Dê a volta junto à manga",
                "Clique na superfície para marcar o primeiro limite. Gire com o botão direito e continue. Feche no primeiro ponto ou pressione Enter.",
            ),
            (
                "3. Repita junto à luva",
                "Faça a segunda volta na mesma malha, sem cruzar a primeira. A cor aparece entre os limites quando você fecha o segundo contorno.",
            ),
            (
                "Para pintar uma faixa só na frente",
                "Use Plano e Entre duas linhas. Desative Atravessar o modelo. Trace duas linhas abertas com a caneta e pressione Enter após cada uma. A projeção segue a vista do primeiro clique.",
            ),
        ),
        "Inverter inclui as faces fora do desenho, inclusive as do verso. Para mudar o que já pintou, use a inversão da máscara da camada.",
    ),
    (
        "Co&rte",
        "Separe uma peça em arquivos STL",
        (
            (
                "Prepare a vista",
                "Use uma malha fechada. Gire a peça antes de começar. A rotação fica bloqueada durante o corte, que atravessa toda a peça.",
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
        "Ao concluir, clique em Exportar peças (.zip). O ZIP contém as peças alinhadas, sem cores. Salve a pintura em .rvp para editar depois.",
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
                "Ctrl + O · Ctrl + S",
                "Abra um modelo ou projeto e salve o trabalho em .rvp. Para enviar a pintura visível ao fatiador, exporte em 3MF.",
            ),
        ),
        "Ao concluir uma curva, o projeto guarda a seleção de faces. Ajuste os pontos e as alças antes de fechar.",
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
QDialog#rvHelp QTabBar::tab:selected:focus {border-color:#FFFFFF;}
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
    dialog.setWindowTitle("Guia rápido • RV PaintCut 3D")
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
