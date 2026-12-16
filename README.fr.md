# FreeHandWork

[English](README.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) ·
[한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md)

![FreeHandWork](docs/assets/fhw.svg)

[Mises à jour et retour arrière · Windows CLI](docs/updates.md)

**Une version communautaire pour Windows avec PowerShell natif, sans WSL ni Git Bash.**

[Microsoft FreeHand](https://github.com/microsoft/FreeHand) · Windows: PowerShell · Linux / macOS: Bash

## Installer depuis les sources

Windows 10 (1809+) / 11 · Python 3.12 · PowerShell 5.1 / 7

Téléchargez et extrayez le ZIP via Code. Ouvrez PowerShell dans le dossier de install.ps1 et lisez le script.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
.\.venv\Scripts\freehand.exe --version
```

Le lanceur est ajouté au PATH utilisateur. Ouvrez une nouvelle console dans un projet de confiance.

> Les commandes utilisent vos droits. Le fournisseur du modèle peut recevoir du code et des résultats.

```powershell
freehand login
freehand
```

- Reprendre: `freehand -c`
- Interface web: `freehand web`
- Quitter: `/quit`

Ce projet est indépendant de Microsoft. Le paquet PyPI freehand-ai installe la version originale.

[Installation et suppression](docs/windows.md) · [Architecture](docs/fhw.md) ·
[Tests locaux (Windows 10)](docs/windows10-validation.md) ·
[Desktop (Node 22.12+)](desktop/README.md) · [MIT](LICENSE)

## Feuille de route

Une TUI plus lisible. Une application de bureau qui trouve sa place sous Windows.
Les mêmes repères sur davantage de systèmes d’exploitation.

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
