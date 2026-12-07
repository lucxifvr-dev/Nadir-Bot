# Cambios

## 2.0.0 · Nadir

Reescritura completa del antiguo *Console AI*.

- Nuevo nombre, logo, banner e identidad visual monocroma.
- Código dividido en 22 módulos (`nadir/cogs/`) con 130 comandos y 3 menús contextuales.
- Configuración por servidor con `/config`, sin tocar archivos.
- Nuevos módulos: economía, perfiles y cumpleaños, niveles, tickets, sorteos, sugerencias,
  starboard, automod, herramientas para desarrolladores y mantenimiento.
- Los botones (roles, tickets, sorteos, sugerencias) sobreviven a reinicios, incluidos los
  botones de rol creados con la versión anterior.
- `/help` interactivo que se genera a partir de los comandos.
- Docker, CI en GitHub Actions y un test que ejecuta todos los comandos.
- Código bajo licencia AGPL-3.0. Nombre, logo y banner reservados (ver `TRADEMARKS.md`).

### Corregido respecto a la versión anterior

- El entorno virtual apuntaba a otro usuario y el bot no arrancaba.
- `requirements.txt` estaba en UTF-16.
- `/server` enviaba URLs de ejemplo y Discord rechazaba el mensaje.
- Los botones de rol respondían dos veces y daban error.
- El intent de presencia era obligatorio y tumbaba el bot si no estaba activado.

## 1.0.0 · Console AI

Versión original: IA, embeds, roles por botón y por reacción, `/info` y `/server`.
