# FreeHandWork

[English](README.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) ·
[한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md)

![FreeHandWork](docs/assets/fhw.svg)

[Actualizaciones y reversión · Windows CLI](docs/updates.md)

**Una versión comunitaria para Windows con PowerShell nativo, sin WSL ni Git Bash.**

[Microsoft FreeHand](https://github.com/microsoft/FreeHand) · Windows: PowerShell · Linux / macOS: Bash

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

## Hoja de ruta

Una TUI más clara. Una aplicación de escritorio que se sienta nativa en Windows.
La misma forma de trabajar en más sistemas operativos.

<a id="support"></a>

## Developers & support

**whiteengineer** · <rezidento.666@gmail.com>

**dedengineer** · <wifidead@gmail.com>

If FHW helps you, donations are welcome and entirely optional. Verify the network and address before sending.

| Asset | Network | Address |
| --- | --- | --- |
| ETH | Ethereum | `0x7C655F3F80d0990a299b987a668a3EE7146622d2` |
| BTC | Bitcoin | `bc1qwz4wmgzhwqh7xaqaa7dcpcpml293zn0mmwdr54` |
| USDT | TRON (TRC-20) | `TMN9aEwK6csVHeVpxN3fJsn1ESGXW5wz65` |
