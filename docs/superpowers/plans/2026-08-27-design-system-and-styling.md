# Design System & Styling Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **CONCLUIDO em 27-08-2026.** 86 testes verdes. Ver "Desvios" no fim.

**Goal:** Aplicar uma folha QSS coesa (paleta SaaS industrial, tipografia e estados de hover) sobre a UI ja funcional, sem tocar em logica.

**Architecture:** Um modulo `theme.py` guarda os tokens de cor/espacamento em Python e monta a QSS por f-string; `assets/app.qss` nao existe como arquivo solto porque uma folha estatica nao consegue derivar tons a partir de um token. `main()` aplica a folha uma vez no `QApplication`, depois do `setStyle("Fusion")` — a ordem importa: o estilo base sobrescreve QSS aplicada antes dele.

**Tech Stack:** Python 3.12, PyQt6 6.11, Qt Style Sheets

**Spec:** `docs/superpowers/specs/2026-08-27-desktop-transition-design.md`

## Global Constraints

- Estilo puramente visual: nenhuma mudanca de comportamento, nenhum widget novo.
- Todos os testes existentes continuam verdes sem alteracao.
- Nenhum token de cor escrito solto no meio de um widget — todos saem de `theme.py`.
- Fontes com fallback declarado; o app nao pode depender de fonte instalada na maquina.
- **QSS nao entende OKLCH.** Qt so aceita `#rrggbb`, `rgb()`, `hsv()` e nomes. A regra
  de colorimetria OKLCH do ecossistema vale para a **autoria** da paleta: cada token
  carrega no comentario o valor OKLCH de origem e o hex convertido e o que vai na folha.

---

### Task 1: Tokens e geracao da folha

**Files:**
- Create: `theme.py`
- Test: `tests/test_theme.py`

**Interfaces:**
- Produces: `TOKENS: dict`, `build_stylesheet() -> str`

- [x] **Step 1: Escrever o teste que falha**

```python
# tests/test_theme.py
import re
import unittest

from theme import TOKENS, build_stylesheet


class TestTheme(unittest.TestCase):
    def test_every_color_token_is_hex(self):
        for name, value in TOKENS.items():
            if name.startswith("color_"):
                self.assertRegex(value, r"^#[0-9a-fA-F]{6}$",
                                 f"{name} nao e hex: Qt nao parseia OKLCH")

    def test_stylesheet_has_no_unresolved_placeholder(self):
        self.assertNotIn("{", build_stylesheet())

    def test_stylesheet_styles_the_core_widgets(self):
        qss = build_stylesheet()
        for widget in ["QGroupBox", "QPushButton", "QTableWidget",
                       "QPlainTextEdit", "QProgressBar"]:
            self.assertIn(widget, qss)

    def test_buttons_declare_a_hover_state(self):
        self.assertIn("QPushButton:hover", build_stylesheet())

    def test_font_stack_declares_a_fallback(self):
        self.assertIn(",", TOKENS["font_family"])


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Rodar e ver falhar**

Run: `python -m unittest tests.test_theme -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'theme'`

- [x] **Step 3: Implementar**

```python
# theme.py
"""Tokens visuais e geracao da folha QSS.

Paleta autorada em OKLCH (regra do ecossistema) e convertida para hex porque
o parser de QSS do Qt nao aceita oklch(). O valor de origem fica no comentario
para que um ajuste futuro parta do espaco perceptual, nao do hex.
"""

TOKENS = {
    # oklch(0.18 0.01 250)
    "color_bg": "#1c1f24",
    # oklch(0.22 0.01 250)
    "color_surface": "#24282f",
    # oklch(0.30 0.01 250)
    "color_border": "#363c45",
    # oklch(0.92 0.01 250)
    "color_ink": "#e6e9ee",
    # oklch(0.72 0.02 250)
    "color_ink_muted": "#9aa4b2",
    # oklch(0.62 0.14 250)
    "color_accent": "#3f7fd4",
    # oklch(0.68 0.14 250)
    "color_accent_hover": "#5695e6",
    "font_family": "Inter, Segoe UI, sans-serif",
    "font_size": "13px",
    "radius": "6px",
    "gap": "8px",
}


def build_stylesheet():
    t = TOKENS
    return f"""
    QWidget {{
        background: {t['color_bg']};
        color: {t['color_ink']};
        font-family: {t['font_family']};
        font-size: {t['font_size']};
    }}
    QGroupBox {{
        border: 1px solid {t['color_border']};
        border-radius: {t['radius']};
        margin-top: 12px;
        padding: {t['gap']};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: {t['gap']};
        color: {t['color_ink_muted']};
    }}
    QLineEdit, QSpinBox {{
        background: {t['color_surface']};
        border: 1px solid {t['color_border']};
        border-radius: {t['radius']};
        padding: 4px 6px;
    }}
    QLineEdit:read-only {{ color: {t['color_ink_muted']}; }}
    QPushButton {{
        background: {t['color_surface']};
        border: 1px solid {t['color_border']};
        border-radius: {t['radius']};
        padding: 5px 12px;
    }}
    QPushButton:hover {{
        background: {t['color_accent']};
        border-color: {t['color_accent_hover']};
    }}
    QPushButton:pressed {{ background: {t['color_accent_hover']}; }}
    QTableWidget {{
        background: {t['color_surface']};
        border: 1px solid {t['color_border']};
        border-radius: {t['radius']};
        gridline-color: {t['color_border']};
    }}
    QTableWidget::item:hover {{ background: {t['color_border']}; }}
    QHeaderView::section {{
        background: {t['color_bg']};
        border: none;
        border-bottom: 1px solid {t['color_border']};
        padding: 6px;
        color: {t['color_ink_muted']};
    }}
    QPlainTextEdit {{
        background: {t['color_surface']};
        border: 1px solid {t['color_border']};
        border-radius: {t['radius']};
        font-family: Consolas, monospace;
    }}
    QProgressBar {{
        background: {t['color_surface']};
        border: 1px solid {t['color_border']};
        border-radius: {t['radius']};
        text-align: center;
    }}
    QProgressBar::chunk {{
        background: {t['color_accent']};
        border-radius: {t['radius']};
    }}
    QSplitter::handle {{ background: {t['color_border']}; }}
    """.strip()
```

- [x] **Step 4: Rodar e ver passar**

Run: `python -m unittest tests.test_theme -v`
Expected: 5 tests, OK

- [x] **Step 5: Commit**

```bash
git add theme.py tests/test_theme.py
git commit -m "feat(theme): design tokens and QSS builder"
```

---

### Task 2: Aplicar a folha e conferir visualmente

**Files:**
- Modify: `main.py`
- Test: `tests/test_theme.py`

**Interfaces:**
- Consumes: `build_stylesheet()`

- [x] **Step 1: Escrever o teste que falha**

```python
# acrescentar a tests/test_theme.py
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication


class TestThemeApplied(unittest.TestCase):
    def test_main_applies_the_stylesheet_after_fusion(self):
        import main
        app = QApplication.instance() or QApplication([])
        app.setStyle("Fusion")
        app.setStyleSheet(main.build_stylesheet())
        self.assertIn("QPushButton:hover", app.styleSheet())
```

- [x] **Step 2: Rodar e ver falhar**

Run: `python -m unittest tests.test_theme -v`
Expected: FAIL com `AttributeError: module 'main' has no attribute 'build_stylesheet'`

- [x] **Step 3: Implementar**

Em `main.py`, importar e aplicar **depois** do `setStyle`:

```python
from theme import build_stylesheet

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")          # primeiro o estilo base
    app.setStyleSheet(build_stylesheet())   # depois a folha, senao Fusion sobrescreve
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
```

- [x] **Step 4: Rodar e ver passar**

Run: `python -m unittest tests.test_theme -v`
Expected: 6 tests, OK

- [x] **Step 5: Conferir o resultado com os olhos**

Run: script que instancia `MainWindow` com a folha aplicada, popula a fila com
duas linhas fake e salva `QWidget.grab()` num PNG. Abrir o PNG.
Expected: grupos com borda arredondada, tabela com header discreto, console
monoespacado, barra de progresso com o accent. Um teste verde que ninguem
olhou nao e verificacao visual.

- [x] **Step 6: Rodar a suite inteira**

Run: `python -m unittest discover -s tests`
Expected: tudo verde — estilo nao pode ter mudado comportamento

- [x] **Step 7: Commit**

```bash
git add main.py tests/test_theme.py
git commit -m "feat(theme): apply the stylesheet on the application"
```

---

## Verification Criteria

1. `python main.py` abre estilizado, sem widget sem cor herdada.
2. Hover em botao e em linha da tabela muda visivelmente.
3. Nenhum token de cor escrito fora de `theme.py`.
4. `python -m unittest discover -s tests` verde.
5. Screenshot conferido a olho.

## Must Haves

1. Paleta e tipografia coesas em toda a UI. (DES-01)
2. Estados de hover distintos em botao, tabela e campo.
3. Zero mudanca de comportamento.

---

## Desvios da execucao

**1. A paleta do plano era o reflexo de categoria.** `#1c1f24` com accent azul
`#3f7fd4` e exatamente o dark SaaS que toda ferramenta de dev usa. Substituida
por ambar (hue 60, da semente do Impeccable) sobre neutro quase acromatico,
com a cor da marca no accent e nao na superficie.

**2. Tema escuro foi confirmado com o Eduardo, nao assumido.** O `CLAUDE.md`
do ecossistema manda validar claro vs escuro antes de escolher. A cena que
decidiu esta em `PRODUCT.md`: sessao noturna longa, luz apagada.

**3. `PRODUCT.md` e `DESIGN.md` criados.** O Impeccable exige o primeiro e
bloqueia sem ele. Derivados da spec existente em vez de entrevista, por opcao
do Eduardo.

**4. Teste `test_no_unresolved_placeholder` estava errado no plano.** Assertava
`"{" not in qss` — mas QSS e sintaxe CSS, cheia de chaves. Trocado por regex
que procura placeholder de f-string nao resolvido (`{nome_do_token}`).

**5. Tres defeitos de layout que so o screenshot pegou.** Nome de arquivo
truncado (`setStretchLastSection` dava o espaco ao Status), botao primario em
largura total (ambar dominando a tela em vez de marcar acao) e setas do
`QSpinBox` como caixas vazias.

**6. Task 3 alem do plano: cor por status na fila.** `Failed` vermelho,
`Running` ambar, `Done` tinta normal, `Queued` mudo. Sem verde: concluir e o
esperado, nao conquista. Serve o principio "estado antes de estetica".

## Evidencia

- 86 testes, `OK`.
- Contraste calculado no proprio teste, nao estimado: todos os pares passam,
  o mais apertado sendo `log_error` sobre `surface` em 5.72:1.
- Tres screenshots conferidos a olho ao longo da iteracao — o primeiro e que
  revelou os defeitos de layout.

## Pendencias fechadas depois (commit `068667d`)

- **Botao de cancelar.** Mutuamente exclusivo com `Processar fila`; o par de
  botoes e o proprio indicador de que ha extracao rodando. Cancelar para a
  fila onde esta, ao contrario de um erro, que faz a fila avancar. A linha
  vira `Canceled` em ambar, e processar de novo devolve as canceladas para
  `Queued`.
- **Estado vazio da fila.** `Arraste PDF, DOCX ou PPTX aqui`, pintado no
  `paintEvent` do viewport.
- **Emoji nos titulos de grupo.** Confirmados pelo Eduardo. Quem estava errado
  era o `DESIGN.md`: a regra virou "sem icone decorativo em botao ou
  controle", e os tres emoji ganharam secao propria explicando por que sao
  ancora de grupo e nao decoracao.

Evidencia: 101 testes verdes; testes provados quebrando o codigo de proposito
(remover o reset dos botoes derruba 1, trocar a mensagem vazia por "Nada aqui"
derruba 2); screenshots dos estados vazio, rodando e cancelado conferidos.
