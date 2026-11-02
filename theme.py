"""Tokens visuais e geracao da folha QSS.

Paleta autorada em OKLCH e convertida para hex porque o parser de QSS do Qt
nao aceita oklch(). O valor de origem fica no comentario de cada token para
que um ajuste futuro parta do espaco perceptual, nao do hex.

Contrato: nenhuma cor pode ser escrita solta num widget. Tudo sai daqui.
Ver DESIGN.md para a racional da paleta e os contrastes medidos.
"""

TOKENS = {
    # Superficies: neutro quase acromatico, com um fio de croma na direcao do
    # mel. A cor da marca vive no accent, nao na superficie.
    "color_bg":           "#0f0d0b",   # oklch(0.160 0.005 60)
    "color_panel":        "#151210",   # oklch(0.185 0.006 60)
    "color_surface":      "#191714",   # oklch(0.205 0.006 60)
    "color_border":       "#36322e",   # oklch(0.320 0.009 60)

    # Texto
    "color_ink":          "#f0eeec",   # oklch(0.950 0.004 60)
    "color_ink_muted":    "#b6b0ab",   # oklch(0.760 0.010 60)

    # Acao: o ambar e a unica cor saturada da janela
    "color_accent":       "#e38d3d",   # oklch(0.720 0.140 60)
    "color_accent_hover": "#f6ab6b",   # oklch(0.800 0.120 60)
    "color_accent_ink":   "#1b0e04",   # oklch(0.180 0.030 60)
    "color_focus":        "#f4a25c",   # oklch(0.780 0.130 60)

    # Niveis de log. warn (hue 88) nao colide com o accent (hue 60) porque
    # nunca dividem papel: accent so preenche controle, warn so pinta texto.
    "color_log_warn":     "#e1b850",   # oklch(0.800 0.130 88)
    "color_log_error":    "#f3625d",   # oklch(0.680 0.180 25)

    # Fonte nativa do Windows: ja instalada, sem download, sem FOUT.
    "font_family": "'Segoe UI Variable Text', 'Segoe UI', sans-serif",
    "font_mono": "'Cascadia Mono', 'Consolas', monospace",
    "font_size": "13px",
    "font_size_small": "12px",
    "font_size_title": "15px",

    "radius": "8px",
    "radius_sm": "6px",
    "gap": "8px",
}


def build_stylesheet():
    """Monta a QSS a partir dos tokens."""
    t = TOKENS
    return f"""
QWidget {{
    background: {t['color_bg']};
    color: {t['color_ink']};
    font-family: {t['font_family']};
    font-size: {t['font_size']};
}}

/* Painel esquerdo: segunda camada neutra, um degrau acima do fundo */
QScrollArea, QScrollArea > QWidget > QWidget {{
    background: {t['color_panel']};
    border: none;
}}

QGroupBox {{
    background: {t['color_panel']};
    border: 1px solid {t['color_border']};
    border-radius: {t['radius']};
    margin-top: 14px;
    padding: 12px {t['gap']} {t['gap']} {t['gap']};
    font-size: {t['font_size_title']};
    font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 4px;
    color: {t['color_ink_muted']};
}}

QLabel {{
    background: transparent;
    color: {t['color_ink_muted']};
    font-weight: 500;
}}

QLineEdit, QSpinBox {{
    background: {t['color_surface']};
    color: {t['color_ink']};
    border: 1px solid {t['color_border']};
    border-radius: {t['radius_sm']};
    padding: 5px {t['gap']};
    selection-background-color: {t['color_accent']};
    selection-color: {t['color_accent_ink']};
}}
QLineEdit:focus, QSpinBox:focus {{
    border-color: {t['color_focus']};
}}
/* read-only diz visualmente: isto se preenche pelo botao, nao digitando */
QLineEdit[readOnly="true"] {{
    color: {t['color_ink_muted']};
}}
QLineEdit:disabled, QSpinBox:disabled {{
    color: {t['color_border']};
}}
QSpinBox::up-button, QSpinBox::down-button {{
    background: {t['color_surface']};
    border: none;
    border-left: 1px solid {t['color_border']};
    width: 16px;
}}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{
    background: {t['color_border']};
}}
QSpinBox::up-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-bottom: 4px solid {t['color_ink_muted']};
    width: 0;
    height: 0;
}}
QSpinBox::down-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 4px solid {t['color_ink_muted']};
    width: 0;
    height: 0;
}}

QPushButton {{
    background: {t['color_surface']};
    color: {t['color_ink']};
    border: 1px solid {t['color_border']};
    border-radius: {t['radius_sm']};
    padding: 6px 14px;
    font-weight: 500;
}}
QPushButton:hover {{
    border-color: {t['color_ink_muted']};
}}
QPushButton:pressed {{
    background: {t['color_bg']};
}}
QPushButton:focus {{
    border-color: {t['color_focus']};
}}
QPushButton:disabled {{
    color: {t['color_border']};
    border-color: {t['color_surface']};
}}

/* Acao primaria: o unico preenchimento saturado da janela */
QPushButton#btn_process {{
    background: {t['color_accent']};
    color: {t['color_accent_ink']};
    border: 1px solid {t['color_accent']};
    font-weight: 600;
    padding: 8px 14px;
}}
QPushButton#btn_process:hover {{
    background: {t['color_accent_hover']};
    border-color: {t['color_accent_hover']};
}}
QPushButton#btn_process:pressed {{
    background: {t['color_accent']};
}}
QPushButton#btn_process:focus {{
    border-color: {t['color_ink']};
}}
/* inativo nunca fica com cor cheia */
QPushButton#btn_process:disabled {{
    background: {t['color_surface']};
    color: {t['color_border']};
    border-color: {t['color_border']};
}}

/* Seletor de fluxo: segmentado, sem cor nova. Marcado = acao (accent);
   a ordem das regras importa: checked vence hover e disabled, focus vence checked */
QPushButton#flow_segment {{
    background: {t['color_surface']};
    color: {t['color_ink_muted']};
    border: 1px solid {t['color_border']};
    border-radius: {t['radius_sm']};
    padding: 6px 14px;
    font-weight: 600;
}}
QPushButton#flow_segment:hover {{
    color: {t['color_ink']};
    border-color: {t['color_ink_muted']};
}}
QPushButton#flow_segment:disabled {{
    color: {t['color_border']};
    border-color: {t['color_surface']};
}}
QPushButton#flow_segment:checked {{
    background: {t['color_accent']};
    color: {t['color_accent_ink']};
    border-color: {t['color_accent']};
}}
QPushButton#flow_segment:focus {{
    border-color: {t['color_focus']};
}}

QRadioButton, QCheckBox {{
    background: transparent;
    color: {t['color_ink']};
    spacing: {t['gap']};
    font-weight: 400;
}}
QRadioButton::indicator, QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid {t['color_border']};
    background: {t['color_surface']};
}}
QRadioButton::indicator {{
    border-radius: 8px;
}}
QCheckBox::indicator {{
    border-radius: 4px;
}}
QRadioButton::indicator:checked, QCheckBox::indicator:checked {{
    background: {t['color_accent']};
    border-color: {t['color_accent']};
}}
QRadioButton::indicator:hover, QCheckBox::indicator:hover {{
    border-color: {t['color_ink_muted']};
}}
QRadioButton:disabled, QCheckBox:disabled {{
    color: {t['color_border']};
}}

QTableWidget {{
    background: {t['color_surface']};
    alternate-background-color: {t['color_surface']};
    border: 1px solid {t['color_border']};
    border-radius: {t['radius']};
    gridline-color: {t['color_border']};
    selection-background-color: {t['color_accent']};
    selection-color: {t['color_accent_ink']};
}}
QTableWidget::item {{
    padding: 6px {t['gap']};
    border: none;
}}
QTableWidget::item:hover {{
    background: {t['color_border']};
}}
QHeaderView::section {{
    background: {t['color_bg']};
    color: {t['color_ink_muted']};
    border: none;
    border-bottom: 1px solid {t['color_border']};
    padding: 7px {t['gap']};
    font-size: {t['font_size_small']};
    font-weight: 600;
}}
QTableCornerButton::section {{
    background: {t['color_bg']};
    border: none;
}}

QPlainTextEdit {{
    background: {t['color_surface']};
    color: {t['color_ink_muted']};
    border: 1px solid {t['color_border']};
    border-radius: {t['radius']};
    padding: {t['gap']};
    font-family: {t['font_mono']};
    font-size: {t['font_size_small']};
    selection-background-color: {t['color_accent']};
    selection-color: {t['color_accent_ink']};
}}

QProgressBar {{
    background: {t['color_surface']};
    color: {t['color_ink']};
    border: 1px solid {t['color_border']};
    border-radius: {t['radius_sm']};
    text-align: center;
    font-size: {t['font_size_small']};
    font-weight: 600;
    max-height: 18px;
}}
QProgressBar::chunk {{
    background: {t['color_accent']};
    border-radius: 5px;
}}

QSplitter::handle {{
    background: {t['color_border']};
    width: 1px;
}}
QSplitter::handle:hover {{
    background: {t['color_accent']};
}}

/* estilizada para nao voltar ao cinza do Fusion no meio do tema escuro,
   mantendo largura e comportamento nativos */
QScrollBar:vertical {{
    background: {t['color_bg']};
    width: 12px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {t['color_border']};
    border-radius: 6px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: {t['color_ink_muted']};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: {t['color_bg']};
    height: 12px;
    margin: 0;
}}
QScrollBar::handle:horizontal {{
    background: {t['color_border']};
    border-radius: 6px;
    min-width: 28px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {t['color_ink_muted']};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
}}

QToolTip {{
    background: {t['color_surface']};
    color: {t['color_ink']};
    border: 1px solid {t['color_border']};
    padding: 4px {t['gap']};
}}
""".strip()
