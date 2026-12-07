# Contribuir a Nadir

Gracias por querer mejorar Nadir. Unas pocas pautas para que todo encaje.

## Preparar el entorno

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
```

## Antes de abrir un pull request

```powershell
ruff check nadir main.py scripts tests
python tests/smoke.py
```

`tests/smoke.py` ejecuta todos los comandos contra un Discord simulado y valida los mensajes
contra los límites de Discord. Si añades un comando, el test lo recoge solo; si necesita un
argumento con un formato especial, añádelo a `SAMPLES` dentro del test.

## Estilo

- Un módulo por archivo en `nadir/cogs/`, registrado en `EXTENSIONS` (`nadir/bot.py`) y en
  `MODULES` (`nadir/cogs/info.py`).
- Todos los mensajes pasan por `nadir/brand.py`: `brand.embed()` para contenido,
  `brand.ok()`, `brand.warn()` y `brand.error()` para respuestas cortas. No metas colores sueltos.
- Textos en español, directos y sin emojis decorativos.
- Las respuestas que solo le importan a quien ejecuta el comando van con `ephemeral=True`.
- Los datos persistentes usan `JsonStore` y se guardan en `data/`.

## Licencia de las contribuciones

Al enviar un pull request aceptas que tu código se publique bajo la licencia
[AGPL-3.0](LICENSE) del proyecto. Las contribuciones no te dan derechos sobre la marca
(nombre, logo ni banner); ver [TRADEMARKS.md](TRADEMARKS.md).

Los archivos nuevos de código empiezan con:

```python
# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
```

## Commits

Mensajes cortos en imperativo: `Añade /weather`, `Corrige el cierre de tickets`.
