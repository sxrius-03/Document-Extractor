# Design — Conversão PDF/imagem → DOCX e seletor de fluxo

Data: 2026-11-01. Autor: Eduardo (decisões) + Claude (rascunho). Status: aguardando aprovação.

## Intenção

Hoje o app só converte documentos para Markdown. O Eduardo quer o caminho
inverso-ish: **devolver um DOCX editável** a partir de (a) PDFs digitais, como
exercícios feitos no Word, e (b) páginas de livro didático em imagem ou PDF
escaneado. O uso final é reeditar o material no Word.

Dois níveis de fidelidade, ditos por ele:

- **PDF digital** (ex.: `tests/Present Perfect x Present Perfect Continuous.pdf`,
  2 páginas, Word, Aptos/Arial 12 pt, só texto): fonte, tamanho, posição do
  texto e imagens o mais próximo possível do original.
- **Imagem / PDF escaneado** (páginas de livro): **não** precisa do mesmo
  estilo; precisa do texto completo e da **hierarquia correta** (títulos,
  subtítulos, parágrafos, listas, tabelas, figuras).

A UI ganha um **seletor** (switch) entre o fluxo "Markdown" (o atual, intacto)
e o fluxo "PDF → DOCX".

## Metas

1. Fluxo DOCX completo na GUI e na API headless (`batch.py` / CLI), mesma fila,
   mesmo log, cancelamento e retomada que o fluxo Markdown.
2. Roteamento automático por conteúdo: PDF com texto selecionável → engine de
   layout; PDF sem texto ou imagem → engine Docling. O usuário não escolhe.
3. DOCX do caminho Docling usa estilos reais do Word (Heading 1/2/3, List
   Bullet/Number, tabelas, figuras inline), não parágrafos formatados à mão.
4. Fluxo Markdown não muda de comportamento.

5. **Correção junto (pedido do Eduardo):** o botão "Adicionar pasta" vira
   **"Adicionar na Fila"**, com menu "Arquivos…" (seleção múltipla) e "Pasta…".
   Hoje só dá para adicionar pasta ou arrastar. Um único botão com menu, porque o
   diálogo nativo do Windows não escolhe arquivo e pasta ao mesmo tempo (decisão
   do Claude). O filtro do diálogo de arquivos segue o fluxo ativo: Markdown =
   PDF/DOCX/PPTX/Samsung Notes; DOCX = PDF e imagens. Vale para os dois fluxos e
   reaproveita `expand_inputs`/`add_files` já existentes.

## Não-metas

- Fidelidade pixel-perfect: Word não tem posicionamento absoluto equivalente ao
  PDF; deriva pequena em colunas/figuras flutuantes é esperada.
- Mesclar várias imagens em um único DOCX (ver "Decisões do Claude").
- Converter DOCX/PPTX/Samsung Notes para DOCX; o fluxo DOCX aceita só PDF e
  imagem.
- Edição do PDF original ou OCR com correção manual.

## Anti-metas (falha mesmo que "funcione")

- Heading marcado como parágrafo comum (hierarquia perdida é o caso de uso todo).
- Fluxo Markdown regredir ou ficar mais lento/instável.
- Texto OCR perdido em silêncio: página que falha tem de aparecer no log.

## Decisões do Eduardo

- Engine para PDF digital: **`pdf2docx`** (sobre PyMuPDF). Proposta do Claude,
  confirmada com "all good".
- Engine para imagem/escaneado: **Docling já instalado** + DOCX montado com
  `python-docx` a partir do `DoclingDocument` (`docling-core` não tem
  serializer DOCX — confirmado em `docling_core/transforms/serializer/`).
- Roteamento automático por detecção de texto selecionável.
- Seletor de fluxo na UI; mockup via Artifact antes de implementar.

## Decisões do Claude (marcadas como minhas)

- **Uma imagem → um DOCX.** Mesclar pasta de imagens em um DOCX ficou sem
  resposta; começo sem mesclagem, entra depois se ele pedir.
- **Seletor = controle segmentado no topo da janela** ("Markdown | PDF → DOCX"),
  que troca o painel esquerdo. A fila e o log são compartilhados.
- **Saída do DOCX** em pasta própria `docx_path` no config (separada de
  `md_path`), espelhando a árvore de entrada como já faz o Markdown.
- **Retomada** usa o mesmo log de conversões, com chave distinta por fluxo, para
  um arquivo convertido em Markdown não ser pulado no fluxo DOCX.
- **Extensões de imagem** (`.png .jpg .jpeg .tif .tiff .bmp .webp`) entram em
  `SUPPORTED_EXTENSIONS`/`detect_kind` por assinatura de conteúdo (como PDF/ZIP
  hoje), mas só são aceitas pelo fluxo DOCX.

## Decisões do Claude após a revisão do construtor

Todas minhas; o Eduardo corrige se discordar.

- **PDF híbrido (algumas páginas sem texto):** roteia por arquivo. Se qualquer
  página não tem texto selecionável, o arquivo inteiro vai para o Docling, que
  também lê PDF com camada de texto. Sem mesclar dois DOCX.
- **Critério de pronto do caminho Docling:** texto completo vale mais que nível
  de título certo; nível incerto vai para o log como `warn`. Figuras recortadas
  da página (não a página inteira). Tabelas viram tabelas reais do Word; sem
  estrutura de tabela detectada, viram parágrafos. Estilos padrão do python-docx,
  sem template.
- **Log de retomada:** chave ganha um campo de fluxo; entradas Markdown antigas
  continuam válidas (ausência do campo = `md`).
- **Falha do spike:** se `pdf2docx` não rodar com o PyMuPDF instalado, parar e
  reportar ao Eduardo com o erro exato, antes de fixar versão ou trocar de engine.
- **Entrada incompatível com o fluxo** (DOCX/PPTX/ZIP no fluxo DOCX, ou troca de
  fluxo com a fila cheia): a linha é ignorada com um `warn` no log e status
  `Failed`; a fila não aborta.
- **Colisão de nome** (`a.pdf` e `a.png` na mesma pasta): nunca sobrescrever em
  silêncio; o segundo ganha sufixo `-2`. Reprocessar o mesmo arquivo de origem
  sobrescreve o seu próprio DOCX.
- **CLI:** `batch.py` mantém códigos de saída e saída JSON atuais; o fluxo entra
  como flag `--to docx`.
- **Idioma de OCR:** sem opção nova; usa o que o motor Docling já faz hoje. O
  painel DOCX tem só os controles do mockup (pasta de saída, Device, Threads).
- **Progresso do caminho digital:** `pdf2docx` converte o arquivo numa chamada;
  log e progresso são por arquivo ali, por página só no Docling.

## Restrições

- `config_schema.py` e `batch.py` continuam **sem Qt**.
- Nada hardcoded: caminhos vêm do config. Dependência nova (`pdf2docx`) com
  versão fixa no `requirements.txt`.
- Engines pesadas rodam em processo isolado (contrato do worker: eventos
  `log|progress|result`, `result` é o terminador). O caminho `pdf2docx` também.
- TDD; e verificação visual da UI nova (Playwright não se aplica a PyQt6 —
  verificar por screenshot da janela real via harness existente em
  `docs/superpowers/plans/2026-08-27-e2e-and-headless-harness.md`).
- Tema: `DESIGN.md` é a fonte; o seletor usa tokens existentes, sem cor nova.
  `DESIGN.md` muda no mesmo commit se uma regra deixar de descrever o código.

## Riscos conhecidos (primeiro passo do plano é um spike)

- `pdf2docx` 0.5.13 pode não casar com PyMuPDF 1.27 instalado. **Provar com o
  PDF de exemplo antes de qualquer UI.**
- O ambiente local roda Python 3.14, enquanto o `GEMINI.md` documenta 3.12;
  conferir qual interpretador o app usa de fato.
- Nível de título via OCR é heurístico; medir contra uma página real de livro.

## Fica a cargo do construtor

Layout interno do módulo (`engines/to_docx.py` ou similar), nomes de função,
heurística de detecção de "tem texto" (ex.: limiar de caracteres por página),
como `batch.py` expõe o fluxo (flag `--to docx` ou subcomando), e a forma exata
dos controles do painel DOCX.
