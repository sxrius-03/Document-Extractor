# Design — Document Extractor

Sistema visual do app desktop PyQt6. A implementacao vive em `theme.py`, que e
a fonte unica: nenhum valor de cor pode ser escrito solto num widget.

## Tema

**Escuro, neutro quase acromatico, com o mel como unica cor de acao.**

A cena que decide (ver `PRODUCT.md`): sessao noturna longa, luz apagada,
monitor unico, o usuario voltando de vez em quando para ver o que terminou.

A cor da marca vive no **accent e na tipografia, nao na superficie**. As
superficies levam apenas 0.005–0.009 de croma na direcao do mel — o suficiente
para nao parecerem cinza morto de sistema, longe do marrom quente que
transformaria a janela num tema "sepia".

Estrategia de cor: **Restrained** (o piso do registro product). O ambar cobre
bem menos de 10% da tela: botao primario, barra de progresso, foco e selecao.

## Paleta

Autorada em OKLCH; o hex e o que vai na QSS, porque o parser do Qt nao entende
`oklch()`. Ambos ficam registrados para que um ajuste futuro parta do espaco
perceptual, nao do hex.

| Token | OKLCH | Hex | Uso |
|---|---|---|---|
| `bg` | `oklch(0.160 0.005 60)` | `#0f0d0b` | Fundo da janela |
| `panel` | `oklch(0.185 0.006 60)` | `#151210` | Painel esquerdo (segunda camada neutra) |
| `surface` | `oklch(0.205 0.006 60)` | `#191714` | Campos, tabela, console |
| `border` | `oklch(0.320 0.009 60)` | `#36322e` | Bordas, grade, divisorias |
| `ink` | `oklch(0.950 0.004 60)` | `#f0eeec` | Texto principal |
| `ink_muted` | `oklch(0.760 0.010 60)` | `#b6b0ab` | Rotulos, cabecalho, log info |
| `accent` | `oklch(0.720 0.140 60)` | `#e38d3d` | Acao primaria, progresso, selecao |
| `accent_hover` | `oklch(0.800 0.120 60)` | `#f6ab6b` | Hover da acao primaria |
| `accent_ink` | `oklch(0.180 0.030 60)` | `#1b0e04` | Texto sobre preenchimento ambar |
| `focus` | `oklch(0.780 0.130 60)` | `#f4a25c` | Anel de foco de teclado |
| `log_warn` | `oklch(0.800 0.130 88)` | `#e1b850` | Log nivel warn, status Canceled |
| `log_error` | `oklch(0.680 0.180 25)` | `#f3625d` | Log nivel error, status Failed |

### Contraste medido

Verificado por calculo, nao por impressao. `tests/test_theme.py` guarda estes
minimos e falha se um token sair da faixa.

| Par | Ratio | Minimo |
|---|---|---|
| `ink` sobre `bg` | 16.76:1 | 4.5 |
| `ink` sobre `surface` | 15.46:1 | 4.5 |
| `ink_muted` sobre `panel` | 8.69:1 | 4.5 |
| `ink_muted` sobre `surface` | 8.34:1 | 4.5 |
| `accent` sobre `bg` | 7.52:1 | 3.0 |
| `accent_ink` sobre `accent` | 7.33:1 | 4.5 |
| `log_error` sobre `surface` | 5.72:1 | 4.5 |
| `log_warn` sobre `surface` | 9.52:1 | 4.5 |

**Colisao conhecida:** `accent` (hue 60) e `log_warn` (hue 88) sao ambos
amarelo-alaranjados, 28° de distancia. Nao se confundem porque nunca aparecem
no mesmo papel: o accent so existe como preenchimento e borda de controle, o
`log_warn` so como texto dentro do console.

## Formatos aceitos

Decididos pelo conteúdo do arquivo (assinatura de bytes), não pela extensão. A
extensão só entra quando o arquivo não pode ser aberto.

| Fluxo | Aceita |
|---|---|
| Markdown | PDF, DOCX, PPTX, Samsung Notes (`.sdocx`, `.spd`) |
| PDF → DOCX | PDF, PNG, JPG/JPEG, TIFF, BMP, WEBP |

## Tipografia

Uma familia so, como manda o registro product. Sem par display/corpo.

- **UI:** `Segoe UI Variable Text, Segoe UI, sans-serif` — a fonte nativa do
  Windows. O app e Windows-first e ela ja esta instalada; nao ha download,
  nao ha FOUT, e a janela combina com o resto do sistema.
- **Log e dados:** `Cascadia Mono, Consolas, monospace`. O log tem caminho de
  arquivo, numero de pagina e mensagem de erro — largura fixa importa.
- Escala fixa em px (nao fluida): `12px` base, `13px` corpo, `15px` titulo de
  grupo. Razao ~1.15, apertada de proposito: ha muitos rotulos por tela e
  contraste exagerado vira ruido.
- Peso carrega hierarquia, nao tamanho: rotulo `500`, titulo de grupo `600`.
- Zero caixa alta em texto de corpo.

## Componentes

Vocabulario unico em toda a janela. Todo controle interativo tem os estados
`default`, `hover`, `focus`, `disabled`.

- **Seletor de fluxo** (`QPushButton` marcável, `objectName` `flow_segment`,
  dois botões num `QButtonGroup` exclusivo): `Markdown` e `PDF → DOCX`, no topo
  da janela. Ao lado, uma linha com a dica do fluxo ativo em `ink_muted`.
  - `default`: fundo `surface`, texto `ink_muted`, borda `border`.
  - `hover`: texto `ink`, borda `ink_muted`.
  - `checked` (fluxo ativo): fundo `accent`, texto `accent_ink`. É a seleção da
    janela, não uma segunda ação primária.
  - `focus`: anel `focus`. `disabled`: cores de `border`.
  - A ordem das regras de QSS importa: `:checked` vence hover e disabled.
  - Desabilitado durante uma execução: o fluxo não troca no meio de um lote.
- **Adicionar na Fila** (`QPushButton` com `QMenu`): secundário (fundo
  `surface`, texto `ink`), com a seta do menu. Menu `Arquivos…` (seleção
  múltipla; o filtro do diálogo segue o fluxo ativo) e `Pasta…` (árvore
  inteira, subpastas incluídas). Um botão só com menu, porque o diálogo nativo
  do Windows não escolhe arquivo e pasta ao mesmo tempo.
  - Pelo `Arquivos…`, arquivo recusado pelo fluxo vira aviso no log
    (`N arquivo(s) ignorado(s) neste fluxo`). Arrastar ou escolher pasta filtra
    em silêncio.
- **QGroupBox** — borda de 1px em `border`, raio 8px, titulo em `ink_muted`
  com peso 600. Agrupa Paths, Processing e OCR.
- **QLineEdit / QSpinBox** — fundo `surface`, borda `border`, raio 6px.
  Read-only usa texto `ink_muted` para dizer visualmente "isto se preenche
  pelo botao ao lado, nao digitando".
- **QPushButton** — dois papeis. Secundario (`Browse`, `Cancelar`): fundo
  `surface`, texto `ink`. Primario (`#btn_process`): fundo `accent`, texto
  `accent_ink`. Hover clareia; foco desenha anel `focus`; disabled perde
  saturacao, nunca fica com cor cheia.
  - Os dois botoes de acao ficam na largura natural, alinhados a direita. Em
    largura total o ambar dominaria a tela em vez de marcar uma acao.
  - `Processar fila` e `Cancelar` sao mutuamente exclusivos: exatamente um
    esta habilitado a cada momento, e isso e o indicador de que ha extracao
    em andamento.
- **QTableWidget** — grade em `border`, cabecalho em `bg` com texto
  `ink_muted` alinhado a esquerda como o dado. A coluna Arquivo estica e a
  Status encolhe para o conteudo: o nome e o dado que importa. Sem zebra:
  a grade ja separa.
  - **Status colorido**, porque a pergunta real e "o que terminou e o que
    quebrou": `Queued` em `ink_muted`, `Running` em `accent`, `Done` em `ink`,
    `Failed` em `log_error`, `Canceled` em `log_warn`. Sem verde — concluir e
    o esperado, nao conquista.
  - **Coluna Motor**: `Layout` ou `OCR`, só no fluxo DOCX (no Markdown a coluna
    fica oculta). Preenche quando o arquivo começa a rodar, não ao enfileirar:
    ler o PDF inteiro na thread da GUI só para rotular a linha travaria a janela.
  - **Estado vazio** desenhado no `paintEvent` do viewport. O texto muda por
    fluxo e ensina a ação e os formatos:
    - Markdown: `Arraste PDF, DOCX, PPTX — ou uma pasta inteira — aqui`
    - DOCX: `Arraste PDF ou imagens — ou uma pasta inteira — aqui`

    Pintar direto evita um `QLabel` sobreposto que teria de ser reposicionado a
    cada resize.
- **QPlainTextEdit (log)** — `surface`, monoespacada, read-only, cor por nivel.
- **QProgressBar** — trilho `surface`, chunk `accent`, texto centralizado em
  `ink`. Altura contida: e indicador, nao protagonista.
- **QScrollBar** — estilizado para nao voltar ao cinza do Fusion no meio do
  tema escuro, mas mantendo largura e comportamento nativos.

## Layout

- `QSplitter` horizontal 40/60. Esquerda configuracao, direita fila + log.
  Nenhum lado colapsa.
- **Barra de fluxo** fica acima do splitter, no topo. O painel esquerdo troca os
  grupos pelo fluxo ativo (por visibilidade: os widgets são os mesmos):
  - Markdown: `Paths` (pasta do Markdown) e `Processing` (Device, Threads e
    `Formulas em LaTeX`).
  - PDF → DOCX: `Paths (DOCX)`, `Motor` e `Processing` (sem `Formulas em LaTeX`;
    a dica diz que Device e Threads valem só para o motor OCR).
- Responsividade e estrutural (o painel esquerdo rola em `QScrollArea`), nunca
  tipografia fluida.
- Espacamento em multiplos de 4: `4 / 8 / 12 / 16`.

## Movimento

Praticamente nenhum, de proposito. QSS nao anima, e o registro product diz que
movimento comunica estado, nao decora. O unico movimento da janela e o
progresso real da barra e o texto entrando no log. Sem sequencia de entrada,
sem transicao de pagina, sem celebracao ao concluir.

## Emoji nos titulos de grupo

Os grupos de configuração levam emoji no título: 📁 Paths (Markdown),
📁 Paths (DOCX) e ⚙️ Processing. O grupo `Motor` não leva: é informativo, não
configura nada. Decisão do Eduardo (D-03 da Fase 4), confirmada na Fase 6.

Não é o mesmo que "ícone decorativo em botão": são marcadores fixos que dão
âncora visual aos grupos do painel rolável, cada um com significado distinto, e
nunca aparecem em controle interativo. A regra abaixo vale para todo o resto.

## Fora do sistema

Estas coisas foram consideradas e recusadas: card em volta de qualquer coisa,
icone decorativo em **botao ou controle**, zebra na tabela, sombra em painel,
gradiente em qualquer lugar, e barra de rolagem custom que quebre o
comportamento nativo.
