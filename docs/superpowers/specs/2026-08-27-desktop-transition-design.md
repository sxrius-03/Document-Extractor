# Document Extractor — v2.0 Desktop Transition (Design Doc)

**Criado:** 2026-08-27 (migrado do GSD `.planning/`)
**Status:** Em execucao — Fases 3 e 4 entregues, 5 a 7 pendentes

## O que e isto

Utilitario **desktop local** de analise de layout e extracao OCR de documentos
(PDF em primeiro lugar, tambem DOCX e PPTX), construido sobre o IBM Docling.
Converte documentos em Markdown de alta fidelidade e recorta as figuras
embutidas, usando CPU ou GPU da propria maquina.

> Historico: ate a Fase 3 isto era um app **web Flask** rodando em
> `127.0.0.1:5000`. O Flask foi removido; a descricao "web-based" que sobrevivia
> no `PROJECT.md` do GSD estava desatualizada e morreu com esta migracao.

## Core Value

Extrair estrutura Markdown fiel e figuras recortadas de documentos locais usando
todo o poder computacional da maquina (CPU/GPU) **sem derrubar a aplicacao**.

## Contexto tecnico

- **Plataforma:** Windows-first. Paths nativos, encoding UTF-8/Unicode, janelas Qt.
- **Stack:** Python 3.12, PyQt6 6.11, IBM Docling 2.95, PyTorch cu128, pytesseract + EasyOCR.
- **Concorrencia em tres camadas:** thread principal Qt (GUI) + thread daemon de
  monitoramento + `multiprocessing.Process` para os modelos pesados.
- **Hardware:** os modelos de layout/tabela consomem muita VRAM. Isolamento
  fora do processo nao e otimizacao, e requisito de sobrevivencia.

## Restricoes globais

Valem para **todo** plano derivado desta spec:

- Todo processamento pesado (Docling/PyTorch) roda em `multiprocessing.Process`
  isolado. Nunca no processo da GUI.
- Nunca chamar `join()` nem `queue.get(block=True)` na thread da GUI.
- Nenhum objeto Qt atravessa a fronteira do `multiprocessing` — nao e picklavel.
- Sem `pywin32` para dialogo/execucao/path: usar API nativa do Qt.
- Entry point unico: `python main.py`.
- Path resolution suporta binario congelado (`sys.frozen`), para PyInstaller.
- Codigo em PEP 8, `snake_case`; documentos de planejamento em pt-BR.
- Datas em `dd-mm-yyyy` e moeda BRL com virgula decimal na UI.

## Arquitetura alvo

```
main.py                 janela, QSplitter, composicao dos paineis
settings_panel.py       painel esquerdo: Paths / Processing / OCR + auto-save
engines/parser.py       parse_document, parser_worker, load/save_config
engines/utils.py        recorte de figuras + OCR compartilhado com a CLI
engines/extract_*.py    extratores por formato (pdf, docx, pptx)
```

Layout: `QSplitter` horizontal 40/60. Esquerda = configuracao + fila de
arquivos. Direita = progresso + console de logs.

## Requisitos

IDs preservados do rastreio GSD — a coluna "Plano" substitui a antiga "Fase".

### Entregues

| ID | Requisito | Plano |
|----|-----------|-------|
| CORE-09 | Remover Flask/rotas/templates/estaticos; entry point desktop unico | `2026-07-04-web-cleanup-pyqt6-base-setup` |
| GUI-01 | Split-pane `QSplitter` (esq. config+fila / dir. progresso+logs) | `2026-08-27-split-pane-ui-settings-panel` |
| GUI-03 | Selecao de pasta por `QFileDialog.getExistingDirectory` na thread principal | `2026-08-27-split-pane-ui-settings-panel` |
| GUI-04 | Painel expoe device (CPU/GPU/Auto), threads e OCR (toggle, exe, idioma) | `2026-08-27-split-pane-ui-settings-panel` |

Requisitos de v1 (CONF-01..03, IMG-01..04, TEST-01..03, CORE-01..08) foram
entregues no milestone v1.0 e estao fechados. CORE-01 (servidor Flask) foi
**invalidado** pelo CORE-09.

### Pendentes

| ID | Requisito | Plano |
|----|-----------|-------|
| GUI-02 | Fila em `QTableWidget` com drag-and-drop de `.pdf`/`.docx`/`.pptx` | `2026-08-27-drag-drop-queue-and-pipeline` |
| CORE-10 | Extracao em `multiprocessing.Process` monitorado por polling nao-bloqueante | `2026-08-27-drag-drop-queue-and-pipeline` |
| GUI-05 | Log em tempo real num `QPlainTextEdit` read-only, colorido por nivel, com scroll-lock | `2026-08-27-drag-drop-queue-and-pipeline` |
| DES-01 | QSS coeso guiado pelo design system `impeccable` | `2026-08-27-design-system-and-styling` |
| TEST-04 | Cobertura automatizada da GUI PyQt6 (dialogos, drag-and-drop, monitor) | distribuido — ver "Decisao: TDD dissolve a fase de testes" |

### Fora de escopo

| Item | Motivo |
|------|--------|
| Preview de Markdown/imagem na UI | Evita dependencia de WebEngine; mantem o app leve |
| Digitar path em campo de texto | Escolha explicita do usuario: so seletor nativo |
| Armazenamento em nuvem | Utilitario local, focado em privacidade |
| Banco de dados de tarefas | Dicionario em memoria basta para execucao local |
| Servidor Flask / rotas web | Substituido pelo app PyQt6 |
| Wrappers Tkinter topmost | Substituidos por `QFileDialog`, nativo e seguro na thread principal |

## Decisoes de design

### D-1: `QSplitter` 40/60 com semeadura explicita de tamanho

`setStretchFactor` sozinho **nao** produz a razao inicial — ele rege apenas a
redistribuicao em resize; o primeiro layout vem do `sizeHint` dos paineis
(medido: 54/46). A razao e semeada com `setSizes([w*0.4, w*0.6])` depois dos
stretch factors. Ambos os paineis sao `setCollapsible(False)`.

### D-2: Auto-save de configuracao, sem botao Salvar

Todo sinal de mudanca alimenta um unico slot `_save_config()` que grava o
schema completo de 7 chaves. As conexoes acontecem **depois** da hidratacao
inicial dos widgets, senao o startup reescreveria o `config.json` sozinho.

### D-3: Validacao de pasta gravavel por escrita real, tentativa unica

`os.access(path, os.W_OK)` devolve `True` no Windows para diretorios cuja ACL
nega escrita. E `tempfile.TemporaryFile(dir=path)` e pior: interpreta o
`PermissionError` como colisao de nome e repete ate `TMP_MAX` (~10 mil vezes) —
medido travando >30s em `C:\Windows\System32\config`, o que congelaria a GUI.
A checagem e um `os.open(probe, O_CREAT|O_EXCL|O_WRONLY)` unico.

### D-4: O protocolo da fila do worker precisa mudar para GUI-05

**Estado atual:** `parser_worker(file_path, queue)` chama `parse_document` e
poe **um unico dict de resultado** na fila, no fim. Nao existe streaming de
progresso nem de log.

**Consequencia:** GUI-05 ("logs em tempo real") nao e so plugar um widget — o
worker precisa emitir mensagens tagueadas ao longo da execucao:

```python
{"type": "log",      "level": "info|warn|error", "message": str}
{"type": "progress", "current": int, "total": int}
{"type": "result",   "success": bool, ...}   # o dict que ja existe hoje
```

O consumidor le com `queue.get_nowait()` num `QTimer` e trata `Empty` como
"nada novo", nunca como erro. `{"type": "result"}` e o unico terminador.

### D-5: Polling por `QTimer`, nao `QThread` bloqueante

O ROADMAP GSD dizia "QThread polling loop". Um `QTimer` de ~100ms na thread da
GUI lendo `queue.get_nowait()` entrega o mesmo resultado sem thread nenhuma,
sem risco de tocar widget fora da thread principal e sem `join()` bloqueante.
Menos codigo, mesma garantia. `CORE-10` continua satisfeito: a exigencia real
e "processo isolado + GUI responsiva", nao "obrigatoriamente um QThread".

### D-6: TDD dissolve a fase de testes

O GSD tinha uma **Fase 7: Testing & Validation** separada, no fim da fila. No
modelo superpowers cada task ja comeca pelo teste que falha, entao uma fase de
testes no fim ou e redundante ou e a confissao de que as anteriores nao
testaram. `TEST-04` passa a ser cumprido dentro dos planos que criam o codigo.

Sobra um resto legitimo que **nao** cabe numa task individual: verificacao
end-to-end do fluxo completo (arrastar N arquivos, processar, conferir os
`.md` e as figuras em disco) e o arnes headless (`QT_QPA_PLATFORM=offscreen`).
Isso vive no plano `2026-08-27-e2e-and-headless-harness`.

**Divida conhecida:** o `SettingsPanel` (Fase 4) foi verificado por script
manual, sem teste automatizado. O plano de e2e/arnes tem a task que fecha isso.

## Historico de fases (GSD) → planos

| Fase GSD | Plano superpowers | Status |
|----------|-------------------|--------|
| 1. Config Path Selector & Testing Setup | — (v1.0, pre-migracao) | Completa 28-05-2026 |
| 2. Unified Image/Figure Cropping & OCR | — (v1.0, pre-migracao) | Completa 28-05-2026 |
| 3. Web Cleanup & PyQt6 Base Setup | `2026-07-04-web-cleanup-pyqt6-base-setup` | Completa 04-07-2026 |
| 4. Split-Pane UI & Settings Panel | `2026-08-27-split-pane-ui-settings-panel` | Completa 27-08-2026 |
| 5. Drag-and-Drop Queue & Pipeline | `2026-08-27-drag-drop-queue-and-pipeline` | Pendente |
| 6. Design System & Styling | `2026-08-27-design-system-and-styling` | Pendente |
| 7. Testing & Validation | `2026-08-27-e2e-and-headless-harness` (reduzido, ver D-6) | Pendente |

## Armadilhas conhecidas

Levantadas na pesquisa de 03-07-2026 e confirmadas em execucao:

1. **Travar o event loop do Qt.** Qualquer chamada >50ms na thread da GUI
   starva o loop e o Windows marca a janela como "(Nao respondendo)". Sintoma
   traicoeiro: o terminal mostra progresso, a barra da GUI fica parada ate o fim.
2. **Fragilidade do `pywin32` em empacotamento.** `ImportError: DLL load failed`
   ao rodar fora da IDE. Evitado usando so API nativa do Qt.
3. **Falha de pickle no `multiprocessing`.** `TypeError: cannot pickle
   'PyQt6.QtCore.QObject'`. Cruzar a fronteira apenas com tipos primitivos.
4. **OOM/`std::bad_alloc` em PDFs grandes.** Mitigado por parsing em chunks de
   20 paginas com GC e limpeza do cache CUDA entre chunks.
5. **Retry silencioso do `tempfile` no Windows.** Ver D-3.

## Referencias

- `docs/ARCHITECTURE.md`, `docs/CONFIGURATION.md`, `docs/DEVELOPMENT.md`,
  `docs/GETTING-STARTED.md`, `docs/TESTING.md` — documentacao do usuario/dev.
- `docs/superpowers/history/` — CONTEXT, SUMMARY e logs de discussao das fases
  3 e 4, preservados na migracao do GSD.


---

## Samsung Notes (.sdocx / .spd) — requisitos confirmados 27-08-2026

Investigado por subagente; formato confirmado por registro do Windows,
manifesto do app instalado e magic bytes.

**`.sdocx` e um container ZIP** (`PK`) com:

```
note.note              metadados
pageIdInfo.dat         UUIDs de pagina
<uuid>.page            camadas, objetos e tracos por pagina
media/N@pdf_*.pdf      o PDF ORIGINAL, intacto
media/N@files_*.jpg    imagens inseridas
```

**`.spd`** e a versao editavel de PDF do Samsung Notes (confirmado pelo
Eduardo). O `.spdf` que aparecia no pedido original nao existe: nao ha nenhum
na maquina e o manifesto do app registra `.spd`.

### Regras de conversao

1. **PDF embutido e o caminho principal.** Presente em 49 de 100 notas reais.
   Entregar ao pipeline Docling que ja existe da texto, tabelas e recorte de
   figuras sem parser novo.
2. **Caixas de texto digitadas sao mantidas.** Ficam no `.page` como UTF-16LE
   com prefixo int32 de contagem de caracteres.
3. **Traco de lapis nao e convertido, mas nao some.** No lugar dele, na
   **posicao onde aparece**, o Markdown recebe o marcador `<parte desenhada>`.
   Decisao do Eduardo: ele precisa saber que havia algo ali.
4. Manuscrito nunca passa por OCR.

### Pendencias

- ~~`parse_document` precisa de `output_base`~~ **feito 27-08-2026**:
  `parse_document(..., output_base=None)` + `_resolve_md_dir()` em
  `engines/parser.py`. `md_path` do config continua vencendo; `output_base` e
  fallback e so a recursao no PDF embutido o usa. Verificado ponta a ponta:
  `python -m batch cs.sdocx --out X` deixou as figuras em `X/imagens/`.
- Ha 474 notas reais (2,5 GB) ja descompactadas em
  `...\SamsungNotes_wyx1vj98g3asy\LocalState\wdoc\<uuid>\`, com o mesmo
  layout de entradas do ZIP. Corpus de teste pronto e provavelmente um caminho
  de conversao em lote mais rapido que exportar nota a nota.
- ~~Prototipo em `scratchpad/extract_sdocx.py`~~ **substituido 27-08-2026**
  por `engines/samsung_notes.py` (guardas de zip slip, zip bomb e assinatura
  ausente mantidas e vistas disparando) + `tests/test_samsung_notes.py`.
  A posicao do `<parte desenhada>` e a do OBJETO dentro do `.page`: cada objeto
  comeca por um UUID ASCII, e a ordem das paginas vem do `pageIdInfo.dat`, nao
  do nome do arquivo no ZIP. Tracos seguidos colapsam num marcador so.
- Nenhum `.spd` real foi exercitado: nao ha nenhum na maquina. O leitor trata
  o `.spd` pelo mesmo container ZIP e falha fechado, com mensagem, se nao for.
