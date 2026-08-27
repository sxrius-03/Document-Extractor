# 04-02 Summary: QFileDialog Nativo, Validacao de Path e Persistencia

**Status:** Complete
**Commit:** `2c8baa5`
**Data:** 2026-08-27

## O que foi entregue

- `_pick_directory(display_widget)` e `_pick_tesseract()` chamando `QFileDialog` direto na thread principal (D-12). Cancelar e no-op. O seletor de Tesseract usa `getOpenFileName` filtrando `*.exe`, nao seletor de pasta.
- `_is_writable_dir(path)` com feedback via `QMessageBox` e comportamento fail-closed: caminho invalido nao e aplicado e o campo mantem o valor anterior.
- `_collect_config()` + `_save_config()`: slot unico alimentado por `buttonClicked`, `valueChanged`, `toggled` e `textChanged` (D-09), conectados em `_connect_signals()` **apos** `_apply_config()` (D-10). Sem botao Salvar.
- `config.json` promovido para as 7 chaves do schema (as tres de OCR incluidas).

## Desvio do plano — a validacao de escrita que travava a GUI

O plano dizia `os.access(path, os.W_OK)`. Dois problemas encontrados na execucao:

1. **`os.access(W_OK)` mente no Windows.** Devolve `True` para diretorios cuja ACL nega escrita — a validacao passaria e a falha so apareceria depois, na hora de gravar o Markdown.
2. **`tempfile.TemporaryFile(dir=path)` — a correcao obvia — trava o processo.** No Windows o `tempfile` interpreta o `PermissionError` de uma pasta protegida como colisao de nome e repete ate `TMP_MAX` (~10 mil tentativas). Medido em `C:\Windows\System32\config`: **mais de 30s sem retornar** (processo morto por timeout). Rodando no slot de um `clicked`, isso congelaria a janela inteira.

**Solucao:** uma tentativa unica de `os.open(probe, O_CREAT | O_EXCL | O_WRONLY)`, `os.close`, `os.remove`. Sem retry, sem biblioteca no meio. Medido: 0.000s nos tres casos (pasta valida, inexistente, protegida).

O `os.remove` da sonda tem `except OSError: pass` deliberado — se o arquivo foi criado mas nao pode ser removido, a pergunta que importava ("da pra escrever aqui?") ja foi respondida com sim. Nao e um catch em volta de checagem de seguranca.

## Verificacao

- Abrir e fechar sem tocar em nada nao altera o `mtime` do `config.json` (sem save espurio no startup).
- `rb_cpu.click()` -> `"device": "cpu"`; threads 4 -> `"num_threads": 4`; OCR on + idioma `eng` -> `"ocr_enabled": true`, `"ocr_language": "eng"`. Todos no disco na hora.
- `md_path` preservado ao longo de todas as gravacoes; JSON continua valido com exatamente as 7 chaves.
- Round-trip: `SettingsPanel` novo restaura device, threads, OCR e idioma exatos.
- `_is_writable_dir`: `.` -> True, `./nao_existe` -> False, `C:\Windows\System32\config` -> False (onde `os.access` retornava True).
- `python -m unittest discover -s tests`: 14 testes, OK.

## Pendente para a Fase 7

Nenhum teste automatizado cobre `SettingsPanel` ainda — a verificacao acima foi feita por script manual. `TEST-04` (Fase 7) precisa fixar pelo menos: no-op de startup, round-trip das 7 chaves e o fail-closed de `_is_writable_dir`.
