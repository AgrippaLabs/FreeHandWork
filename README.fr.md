# FreeHandWork

[English](README.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) ·
[한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md)

![FreeHandWork](docs/assets/fhw.svg)

**Une version communautaire pour Windows avec PowerShell natif, sans WSL ni Git Bash.**

[Microsoft FreeHand](https://github.com/microsoft/FreeHand) · Windows: PowerShell · Linux / macOS: Bash

Terminal web ConPTY, saisie Unicode et gestion des processus par Job Objects.

**[Télécharger le ZIP stable](https://github.com/AgrippaLabs/FreeHandWork/archive/refs/heads/fhw-stable.zip)**

[v0.1.6-fhw.4 · Windows Community Preview](docs/releases/0.1.6-fhw.4.md)

> Choisissez le ZIP ou la version gérée. Si WinGet propose les outils manquants, `y` accepte et Entrée annule.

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

## `/go 2.2` · Intelligent AUTO

`/go Vérifie la compilation`

<table>
<tr>
<td width="50%"><strong>Choisir une tâche</strong><br><code>/go queue</code></td>
<td width="50%"><strong>Répondre</strong><br><code>/go answer …</code></td>
</tr>
<tr>
<td width="50%"><strong>Régler les limites</strong><br><code>/go budget</code></td>
<td width="50%"><strong>Vérifier le résultat</strong><br><code>/go status</code></td>
</tr>
</table>

Branche de développement. Le lancement ou la reprise peut entraîner des frais.
[Guide](docs/go.md) · `/go pause` · `/go resume` · `/go renew`

[Mises à jour et retour arrière · Windows CLI](docs/updates.md)

## Mises à jour et retour arrière

Python 3.12 (`py.exe`) · Git · uv

Depuis le ZIP vérifié, installez la version `fhw-stable` d’AgrippaLabs.

```powershell
$url = 'https://github.com/AgrippaLabs/FreeHandWork.git'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install-runtime.ps1 -Source $url -AddToPath
```

Rouvrez PowerShell. Vérifiez le lanceur avant de rechercher, installer ou annuler une mise à jour.

- `Get-Command freehand -All` · `freehand --version`
- `freehand update --check` · `freehand update` · `freehand update --rollback`

Retirer du PATH sans effacer les données:

- ZIP: `.\uninstall.ps1`
- `fhw-stable`: `.\install-runtime.ps1 -RemoveFromPath`

[CLI](docs/usage.md) · [Web](docs/web-ui.md) · [Desktop · experimental](desktop/README.md)

## Feuille de route

Une TUI plus lisible. Une application de bureau qui trouve sa place sous Windows.
Les mêmes repères sur davantage de systèmes d’exploitation.

<a id="support"></a>

## Équipe et soutien

**whiteengineer** · <rezidento.666@gmail.com>

**dedengineer** · <wifidead@gmail.com>

Les dons sont facultatifs. Vérifiez le réseau et l’adresse avant tout envoi.

| Asset | Network | Address |
| --- | --- | --- |
| ETH | Ethereum | `0x7C655F3F80d0990a299b987a668a3EE7146622d2` |
| BTC | Bitcoin | `bc1qwz4wmgzhwqh7xaqaa7dcpcpml293zn0mmwdr54` |
| USDT | TRON (TRC-20) | `TMN9aEwK6csVHeVpxN3fJsn1ESGXW5wz65` |
