"""Fila de documentos do Document Extractor.

Expoe o filtro de formatos suportados e o QTableWidget que aceita drop.
"""

import os

SUPPORTED_EXTENSIONS = frozenset({".pdf", ".docx", ".pptx"})


def supported_paths(urls):
    """Filtra QUrls, devolvendo so caminhos locais de formato suportado."""
    paths = []
    for url in urls:
        if not url.isLocalFile():
            continue
        path = url.toLocalFile()
        if os.path.splitext(path)[1].lower() in SUPPORTED_EXTENSIONS:
            paths.append(path)
    return paths
