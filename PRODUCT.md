# Document Extractor

## Register

**Product.** App UI de ferramenta: o usuario esta numa tarefa, a interface serve
o trabalho e some. Nao ha superficie de marketing, landing page ou conteudo
editorial neste projeto.

## O que e

Utilitario desktop local (PyQt6) que converte documentos — PDF em primeiro
lugar, tambem DOCX e PPTX — em Markdown de alta fidelidade e recorta as figuras
embutidas, usando o IBM Docling com aceleracao por GPU da propria maquina.

Roda inteiramente offline. Nada sai do computador.

## Para quem

Um usuario unico: o Eduardo. Estudante/pesquisador processando artigos
academicos para o TCC e material de aula. Le e escreve codigo, entende o que
CPU/GPU e OCR significam, e nao quer nada explicado duas vezes.

Consequencias diretas disso:

- Densidade e virtude. Ele prefere ver 12 arquivos na fila a ver 4 com
  respiro decorativo.
- Termos tecnicos ficam. "Device", "threads", "Tesseract" sao o vocabulario
  dele, nao jargao a ser traduzido.
- Erro tecnico aparece cru. `std::bad_alloc no chunk 2` diz mais do que
  "algo deu errado".

## Cena de uso

Onze da noite, luz do quarto apagada, monitor unico. Ele arrasta seis PDFs de
agronomia para a fila, clica em processar e fica olhando o log rolar por
alguns minutos enquanto a GPU trabalha. Sai para fazer outra coisa, volta, e
precisa saber em um olhar o que terminou e o que quebrou.

Essa cena decide o tema: **escuro**. Nao por ser ferramenta de dev, mas porque
a sessao real e longa, noturna e no escuro.

## O que o produto promete

Extrair a estrutura do documento com fidelidade e **sem derrubar a aplicacao**,
usando todo o poder da maquina. Um `bad_alloc` na pagina 300 nao pode custar o
lote inteiro nem levar a janela junto.

## Personalidade

Instrumento de oficina, nao aplicativo de consumo. Preciso, silencioso, legivel
de longe. A interface nao comemora quando termina; ela mostra o estado e sai da
frente.

## Anti-referencias

- **Dashboard SaaS azul-acinzentado.** O reflexo automatico para "ferramenta"
  e `#1c1f24` com accent `#3f7fd4`. Foi exatamente o que o primeiro rascunho
  desta fase propos, e e o que faz toda ferramenta parecer a mesma.
- **Cards.** Nao ha nada aqui que peca card. A fila e uma tabela, os ajustes
  sao um formulario agrupado, o log e um bloco de texto.
- **Celebracao de conclusao.** Nada de check verde animado, toast ou confete.
  O status da linha muda para `Done` e pronto.
- **Traducao de termos tecnicos.** "Dispositivo de processamento" no lugar de
  "Device" nao ajuda este usuario.
- **Modal.** Configuracao mora no painel, sempre visivel. Dialogo so para
  selecao nativa de arquivo e para erro que exige decisao.

## Principios de design

1. **Estado antes de estetica.** Toda linha da fila e todo evento de log
   respondem "em que pe isto esta?" antes de qualquer consideracao visual.
2. **Uma cor de acao.** O ambar marca acao primaria, selecao e progresso. Nada
   mais recebe cor saturada. Estado inativo nao ganha cor cheia.
3. **A mensagem real sobrevive.** Erro do Docling, do PyTorch ou do sistema de
   arquivos chega ao log com o texto original, nao resumido.
4. **Densidade legivel.** Tabela e formulario compactos, mas todo texto de
   corpo passa de 4.5:1 de contraste. Densidade nunca e paga com cinza claro.
5. **A janela nunca congela.** Trabalho pesado em processo isolado; a UI segue
   arrastavel e clicavel durante a extracao inteira.
