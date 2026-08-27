# Entrada unica da suite. Roda sem display.
# Sem acento nem em-dash neste arquivo: powershell.exe nao-interativo corrompe
# esses bytes e quebra o parser com erro que nao tem relacao com a logica.

$env:QT_QPA_PLATFORM = "offscreen"

Set-Location -Path $PSScriptRoot
python -m unittest discover -s tests -v

exit $LASTEXITCODE
