# FreeHandWork

[English](README.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) ·
[한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md)

![FreeHandWork](docs/assets/fhw.svg)

**Una versión comunitaria para Windows con PowerShell nativo, sin WSL ni Git Bash.**

[Microsoft FreeHand](https://github.com/microsoft/FreeHand) · Windows: PowerShell · Linux / macOS: Bash

ConPTY para la terminal web, texto Unicode y control de procesos con Job Objects.

**[Descargar ZIP estable](https://github.com/AgrippaLabs/FreeHandWork/archive/refs/heads/fhw-stable.zip)**

[v0.1.6-fhw.4 · Windows Community Preview](docs/releases/0.1.6-fhw.4.md)

> Elige ZIP o instalación con actualizaciones, no ambas. WinGet ofrece instalar lo que falta: `y` acepta, Enter cancela.

## Instalar desde el código fuente

Windows 10 (1809+) / 11 · Python 3.12 · PowerShell 5.1 / 7

Descarga y extrae el ZIP desde Code. Abre PowerShell en la carpeta de install.ps1 y revisa el script.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
.\.venv\Scripts\freehand.exe --version
```

El instalador añade el lanzador a tu PATH. Abre otra ventana y entra en un proyecto de confianza.

> Los comandos usan tus permisos. El proveedor del modelo puede recibir código y resultados.

```powershell
freehand login
freehand
```

- Reanudar: `freehand -c`
- Interfaz web: `freehand web`
- Salir: `/quit`

No es una distribución oficial de Microsoft. El paquete freehand-ai de PyPI instala el original.

[Instalar y quitar](docs/windows.md) · [Arquitectura](docs/fhw.md) ·
[Pruebas locales (Windows 10)](docs/windows10-validation.md) ·
[Desktop (Node 22.12+)](desktop/README.md) · [MIT](LICENSE)

## `/go 2.2` · Intelligent AUTO

`/go Comprueba la compilación`

<table>
<tr>
<td width="50%"><strong>Elegir tarea</strong><br><code>/go queue</code></td>
<td width="50%"><strong>Responder</strong><br><code>/go answer …</code></td>
</tr>
<tr>
<td width="50%"><strong>Ajustar límites</strong><br><code>/go budget</code></td>
<td width="50%"><strong>Revisar el resultado</strong><br><code>/go status</code></td>
</tr>
</table>

Rama de desarrollo. Iniciar o reanudar una tarea puede generar cargos.
[Guía](docs/go.md) · `/go pause` · `/go resume` · `/go renew`

[Actualizaciones y reversión · Windows CLI](docs/updates.md)

## Actualizaciones y reversión

Python 3.12 (`py.exe`) · Git · uv

Desde el ZIP revisado, instala la versión de `fhw-stable` de AgrippaLabs.

```powershell
$url = 'https://github.com/AgrippaLabs/FreeHandWork.git'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install-runtime.ps1 -Source $url -AddToPath
```

Abre otra consola. Comprueba el lanzador antes de consultar, instalar o revertir una versión.

- `Get-Command freehand -All` · `freehand --version`
- `freehand update --check` · `freehand update` · `freehand update --rollback`

Quitar del PATH sin borrar los datos:

- ZIP: `.\uninstall.ps1`
- `fhw-stable`: `.\install-runtime.ps1 -RemoveFromPath`

[CLI](docs/usage.md) · [Web](docs/web-ui.md) · [Desktop · experimental](desktop/README.md)

## Hoja de ruta

Una TUI más clara. Una aplicación de escritorio que se sienta nativa en Windows.
La misma forma de trabajar en más sistemas operativos.

<a id="support"></a>

## Desarrolladores y apoyo

**whiteengineer** · <rezidento.666@gmail.com>

**dedengineer** · <wifidead@gmail.com>

Las donaciones son opcionales. Verifica la red y la dirección antes de enviar.

| Asset | Network | Address |
| --- | --- | --- |
| ETH | Ethereum | `0x7C655F3F80d0990a299b987a668a3EE7146622d2` |
| BTC | Bitcoin | `bc1qwz4wmgzhwqh7xaqaa7dcpcpml293zn0mmwdr54` |
| USDT | TRON (TRC-20) | `TMN9aEwK6csVHeVpxN3fJsn1ESGXW5wz65` |
