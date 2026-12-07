<p align="center">
  <img src="assets/banner.png" alt="Nadir" width="100%">
</p>

<p align="center">
  <a href="../../actions/workflows/check.yml"><img src="../../actions/workflows/check.yml/badge.svg" alt="check"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-c9ccd3?labelColor=0b0b0e" alt="python">
  <img src="https://img.shields.io/badge/discord.py-2.7-c9ccd3?labelColor=0b0b0e" alt="discord.py">
  <img src="https://img.shields.io/badge/licencia-AGPL--3.0-c9ccd3?labelColor=0b0b0e" alt="AGPL-3.0">
</p>

**Nadir** es el bot de **Underworld/Sky**. Su nombre viene del punto más bajo de la esfera
celeste, el que queda justo bajo tus pies: entre el cielo y el abismo.

Modera, organiza, recuerda y conversa. Tiene 130 comandos repartidos en 22 módulos, se
configura entero desde Discord y todos sus mensajes comparten un mismo estilo, plata sobre negro.

<p align="center">
  <a href="#módulos">Módulos</a> ·
  <a href="#instalación">Instalación</a> ·
  <a href="#variables-de-entorno">Configuración</a> ·
  <a href="#desarrollo">Desarrollo</a> ·
  <a href="CHANGELOG.md">Cambios</a>
</p>

## Módulos

| | comandos |
|---|---|
| **General** | `/help` `/info` `/server` `/user` `/avatar` `/banner` `/servericon` `/membercount` `/ping` |
| **Inteligencia** | `/ask` `/ai reset` `/ai status`. También responde en su canal o cuando lo mencionas |
| **Economía** | `/balance` `/daily` `/work` `/pay` `/bet` `/richest` `/shop` `/buy` `/eco dar` `/eco tienda` |
| **Social** | `/profile` `/bio` `/rep` `/birthday set·remove·list` y el menú contextual *Ver perfil* |
| **Niveles** | `/rank` `/leaderboard` `/xp dar·reset`, con roles de recompensa por nivel |
| **Sugerencias** | `/suggest` con votación ▲▼ e hilo propio; `/suggestion aprobar·rechazar` |
| **Tickets** | `/ticket panel·cerrar·add·remove`, con transcripción al cerrar |
| **Sorteos** | `/giveaway crear·terminar·reroll·lista` |
| **Utilidad** | `/poll` `/remind crear·lista·borrar` `/afk` `/roleinfo` `/channelinfo` `/emoji` `/snipe` |
| **Herramientas** | `/calc` `/timestamp` `/qr` `/firstmessage` `/github user·repo` `/pypi` `/npm` y *Citar mensaje* |
| **Diversión** | `/roll` `/coinflip` `/choose` `/oracle` `/ship` `/rate` `/reverse` `/dev hash·base64·password·color` |
| **Roles** | `/roles` (botones) y `/reactionroles crear·quitar·lista` |
| **Anuncios** | `/embed` `/editembed` `/say` |
| **Moderación** | `/warn` `/warnings` `/clearwarns` `/timeout` `/untimeout` `/kick` `/ban` `/unban` `/nick` `/role dar·quitar` `/clear` `/purgebots` `/slowmode` `/lock` `/unlock` `/hide` `/unhide` y *Reportar mensaje* |
| **Automático** | automod (invitaciones, enlaces, menciones, spam), starboard, bienvenidas, logs, cumpleaños |
| **Ajustes** | `/config ver·bienvenida·logs·autorol·ia·niveles·nivelrol·starboard·tickets·automod·sugerencias·cumpleanos·reportes·reset` |
| **Sistema** | `/stats` y `/owner reload·sync·servers·status` |

Los botones de roles, tickets, sorteos y sugerencias siguen funcionando después de reiniciar el bot.

## Instalación

### 1. Crear el bot

1. Entra en el [Developer Portal](https://discord.com/developers/applications) y crea una aplicación llamada **Nadir**.
2. Sube `assets/logo.png` como icono de la aplicación y del bot.
3. En **Bot**, copia el token y activa **Server Members Intent** y **Message Content Intent**.
4. En **OAuth2 → URL Generator** marca `bot` y `applications.commands`, y como permiso **Administrator**
   (o, si prefieres afinar: gestionar roles, canales, mensajes, apodos y emojis; expulsar, banear y aislar
   miembros; enviar mensajes, insertar enlaces, adjuntar archivos, añadir reacciones y leer el historial).
   Abre la URL generada para invitarlo.
5. En los ajustes del servidor, arrastra el rol de Nadir **por encima** de los roles que vaya a repartir.

> **¿Cómo saco un ID?** Activa *Ajustes de usuario → Avanzado → Modo desarrollador* y haz clic derecho
> sobre tu usuario, un canal o el servidor → **Copiar ID**.

### 2. Ejecutarlo

Con Python 3.11 o superior:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # rellena TOKEN y OWNER_ID
python main.py
```

O con Docker:

```bash
cp .env.example .env
docker compose up -d --build
```

### 3. Configurarlo en tu servidor

```
/config logs canal:#logs
/config bienvenida canal:#bienvenidas
/config sugerencias canal:#sugerencias
/config cumpleanos canal:#general
/config starboard canal:#destacados minimo:3
/config tickets categoria:Soporte staff:@Staff
/config automod invitaciones:True spam:True menciones:5
/ticket panel canal:#soporte
/config ver
```

## Variables de entorno

| variable | |
|---|---|
| `TOKEN` · `OWNER_ID` | obligatorias |
| `GUILD_ID` | registra los comandos al instante en ese servidor |
| `GROQ_API_KEY` | activa la IA ([consíguela aquí](https://console.groq.com/keys)); sin ella todo lo demás funciona |
| `BRAND_ICON_URL` · `BRAND_BANNER_URL` | logo del pie de los mensajes y banner de `/info` y bienvenidas. Puedes usar los de `assets/` subidos al repositorio |
| `PORT` | abre `/health` para hostings que lo exigen |

La lista completa está en [`.env.example`](.env.example).

## Desarrollo

```
main.py                 arranque
nadir/
  bot.py                carga de módulos y registro de comandos
  brand.py              paleta y plantilla de mensajes
  settings.py           ajustes por servidor (/config)
  cogs/                 un archivo por módulo
assets/                 logo y banner (SVG y PNG)
tests/smoke.py          ejecuta todos los comandos contra un Discord simulado
scripts/check.py        comprueba que todo carga
```

Antes de subir cambios:

```powershell
python tests/smoke.py
```

El test genera argumentos para cada comando, lo ejecuta con una interacción simulada,
comprueba que responde y valida cada embed contra los límites de Discord. La CI lo ejecuta en cada push.

Para añadir un módulo, crea `nadir/cogs/mimodulo.py` con su `setup`, añádelo a `EXTENSIONS` en
`nadir/bot.py` y a `MODULES` en `nadir/cogs/info.py`. Usa `brand.embed()`, `brand.ok()` y `brand.error()`.

## Solución de problemas

| síntoma | causa |
|---|---|
| `Faltan intents privilegiados` al arrancar | activa *Server Members* y *Message Content* en el Developer Portal |
| `TOKEN inválido` | regenera el token en **Bot → Reset Token** |
| no aparecen los comandos | pon `GUILD_ID` en `.env`; sin él Discord puede tardar hasta una hora |
| "No puedo asignar ese rol" | sube el rol de Nadir por encima de ese rol |
| la IA dice que está desactivada | falta `GROQ_API_KEY` o ya no es válida |

## Más

- [Cómo contribuir](CONTRIBUTING.md)
- [Seguridad](SECURITY.md)
- [Historial de cambios](CHANGELOG.md)
- [Uso de la marca](TRADEMARKS.md)

## Licencia y marca

Nadir es **código abierto, pero no de dominio público**.

- **El código** se distribuye bajo [GNU AGPL-3.0](LICENSE). Puedes estudiarlo y modificarlo, pero
  cualquier versión que publiques **o que ejecutes como bot para otros** debe publicar también su
  código completo bajo la misma licencia y conservar la autoría original ([NOTICE](NOTICE)).
- **La marca** (el nombre *Nadir* para este bot, el logo, el banner y todo `assets/`) es de
  lucxifvr, con todos los derechos reservados. Si haces un fork, cambia el nombre y la imagen.
  Detalles en [TRADEMARKS.md](TRADEMARKS.md).

<p align="center">
  <img src="assets/logo.png" width="48" alt=""><br>
  <sub>Creado por <a href="https://lucxifvr-dev.github.io/">lucxifvr</a> para Underworld/Sky</sub>
</p>
