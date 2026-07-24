# pingUP

Herramienta de testing de red: togglea latencia simulada (delay + jitter)
con un hotkey, y muestra un visor de ping en pantalla con lista expandible
de servidores. Pensada para probar apps propias bajo condiciones de red
lenta, no para uso en partidas de terceros.

## Que hace

- **Ctrl+Alt+P**: activa/desactiva latencia simulada en tu conexion
  (netem en Linux, WinDivert en Windows).
- **Ctrl+Alt+O**: muestra/oculta el visor de ping.
- **Click en el visor**: expande/colapsa una lista con ping a otros
  servidores (configurable).
- El visor se auto-oculta a los N segundos despues de desactivar el lag,
  y vuelve solo si el lag esta activo aunque lo hayas ocultado.

## Instalacion

### Linux

```bash
sudo ./linux/install.sh [interfaz] [delay_ms] [jitter_ms]
./linux/install-overlay.sh [target] [autohide_segundos]
```

Sin argumentos, `install.sh` pregunta que interfaz de red usar. El
primero requiere root (crea un servicio systemd de sistema); el segundo
corre como tu usuario normal (servicio systemd `--user`).

Desinstalar:

```bash
sudo ./linux/uninstall.sh
systemctl --user disable --now pingup-overlay.service
```

### Windows

Abrir PowerShell **como Administrador** y correr:

```powershell
.\windows\install.ps1 [-DelayMs 150] [-JitterMs 50] [-Target "8.8.8.8"] [-AutoHideSeconds 10]
```

Sin `-IfIndex`, pregunta que interfaz de red usar. Crea dos tareas
programadas (`PingUpKeyPing` con privilegios elevados, `PingUpOverlay`
sin privilegios) que arrancan al iniciar sesion.

Desinstalar:

```powershell
Unregister-ScheduledTask -TaskName PingUpKeyPing -Confirm:$false
Unregister-ScheduledTask -TaskName PingUpOverlay -Confirm:$false
```

## Configuracion de targets

La lista expandible del visor se define en un archivo JSON que se
autogenera al primer uso:

- Linux: `~/.config/pingUP/targets.json`
- Windows: `%APPDATA%\pingUP\targets.json`

Cada entrada es `{"label": ..., "host": ..., "port": 443}`, con un
campo opcional `"platforms": ["windows"]` para que solo aparezca en
ese sistema operativo. La entrada de LoL usa `"dynamic": "lol_match"`
en vez de un host fijo: busca la IP real del servidor de partida via
las conexiones activas del proceso del juego (solo Windows, requiere
`psutil`), en vez de pingear un host publico (que suele estar detras
de un CDN y no refleja la latencia real de partida).

## Limitaciones

- Los hosts publicos de LoL/Roblox/FC26 (salvo la deteccion dinamica
  de LoL) son infraestructura oficial conocida de cada proveedor, no
  el servidor exacto de partida — varios estan detras de CDNs
  (Cloudflare, Akamai) que terminan la conexion cerca tuyo sin
  importar donde este el datacenter real. Sirven como referencia,
  no como medicion exacta.
- El toggle de latencia afecta **toda** la conexion de la interfaz
  elegida mientras esta activo, no solo una app puntual.

## Licencia

Uso no comercial, con atribucion. Ver [LICENSE](LICENSE).
