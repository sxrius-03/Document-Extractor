# Tests package initializer
import os

# Toda a suite roda sem display. Definido aqui para que qualquer arquivo de
# teste novo herde, em vez de depender de lembrar do setdefault local.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
