# 04-01 Summary: Split-Pane Layout & Settings Widgets

**Status:** Complete
**Commit:** `843ec08`
**Data:** 2026-08-27

## O que foi entregue

- `settings_panel.py` (novo, raiz): `DEFAULT_CONFIG` com as 7 chaves canonicas, `load_merged_config()` (merge nao-destrutivo sobre o `config.json` existente) e `SettingsPanel(QWidget)` com os grupos "📁 Paths", "⚙️ Processing" e "🔍 OCR".
- `main.py`: placeholder da Fase 3 removido, `QSplitter` horizontal como central widget — esquerda em `QScrollArea` com o `SettingsPanel`, direita com o label `Drop files to start extraction` (ponto de extensao da Fase 5).

## Desvio do plano

**`setStretchFactor` sozinho nao produz a razao 40/60 inicial.** Medido: o primeiro layout nasceu 551/469 (54/46), porque os stretch factors so regem a redistribuicao em *resize* — a divisao inicial vem do `sizeHint` dos paineis. Corrigido semeando `setSizes([width*0.4, width*0.6])` **depois** dos stretch factors. Verificado: 408/612 no start e 40/60 mantido apos resize para 1400px.

Tentativa intermediaria que nao funciona: `setSizes([2, 3])` com numeros proporcionais em vez de pixels — o Qt distribuiu o espaco restante por conta propria e entregou 30/70.

## Verificacao

- `python main.py` abre sem traceback; janela fecha com exit code 0.
- Splitter 408/612 (40/60) no start; 558/838 (40/60) apos resize.
- `moveSplitter` nos dois extremos nao colapsa nenhum painel (minimos 70 / 163).
- `config.json` (`device: "gpu"`, `md_path`) hidrata os widgets no start.
- `.connect(` ausente do arquivo nesta etapa (auto-save e do 04-02).
- `python -m unittest discover -s tests`: 14 testes, OK.
- Screenshot via `QWidget.grab()` conferido.

## Notas para a Fase 5

`MainWindow._build_right_panel` guarda `self.right_panel` — a fila (`QTableWidget`) e o `QPlainTextEdit` de logs entram ali. `MainWindow.settings_panel` da acesso aos widgets de config para o disparo do `parser_worker`.
