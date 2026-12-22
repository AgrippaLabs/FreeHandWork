# FreeHandWork

[English](README.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) ·
[한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md)

![FreeHandWork](docs/assets/fhw.svg)

**Windows で PowerShell を使える独立したコミュニティ版です。WSL も Git Bash も不要です。**

[Microsoft FreeHand](https://github.com/microsoft/FreeHand) · Windows: PowerShell · Linux / macOS: Bash

Web 端末に ConPTY を採用し、Unicode 入力と Job Objects によるプロセス管理に対応。

**[安定版をダウンロード (ZIP)](https://github.com/AgrippaLabs/FreeHandWork/archive/refs/heads/fhw-stable.zip)**

[v0.1.6-fhw.4 · Windows Community Preview](docs/releases/0.1.6-fhw.4.md)

> ZIP 版か更新対応版のどちらかを選択します。WinGet で不足分を導入する場合は `y`、中止は Enter です。

## ソースからインストール

Windows 10 (1809+) / 11 · Python 3.12 · PowerShell 5.1 / 7

Code メニューから ZIP を取得して展開します。install.ps1 のあるフォルダーで PowerShell を開き、内容を確認して実行します。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
.\.venv\Scripts\freehand.exe --version
```

ユーザーの PATH に追加されます。新しい PowerShell で信頼できる作業フォルダーに移動してください。

> コマンドは利用者の権限で動作し、コードや出力がモデル提供元に送られる場合があります。

```powershell
freehand login
freehand
```

- 前回のセッションを再開: `freehand -c`
- ブラウザー: `freehand web`
- 終了: `/quit`

Microsoft の公式版ではありません。PyPI の freehand-ai は元のプロジェクトです。

[導入と削除](docs/windows.md) · [設計](docs/fhw.md) · [ローカル検証 (Windows 10)](docs/windows10-validation.md) ·
[Desktop (Node 22.12+)](desktop/README.md) · [MIT](LICENSE)

## `/go 2.2` · Intelligent AUTO

`/go ビルドを確認して`

<table>
<tr>
<td width="50%"><strong>タスクを選択</strong><br><code>/go queue</code></td>
<td width="50%"><strong>質問に回答</strong><br><code>/go answer …</code></td>
</tr>
<tr>
<td width="50%"><strong>上限を設定</strong><br><code>/go budget</code></td>
<td width="50%"><strong>結果を確認</strong><br><code>/go status</code></td>
</tr>
</table>

開発ブランチです。タスクの開始や再開には料金が発生する場合があります。
[ガイド](docs/go.md) · `/go pause` · `/go resume` · `/go renew`

[更新とロールバック · Windows CLI](docs/updates.md)

## 更新とロールバック

Python 3.12 (`py.exe`) · Git · uv

確認済みの ZIP から AgrippaLabs の `fhw-stable` をインストールします。

```powershell
$url = 'https://github.com/AgrippaLabs/FreeHandWork.git'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install-runtime.ps1 -Source $url -AddToPath
```

PowerShell を開き直し、起動先を確認します。更新の確認、適用、前の版への復帰は個別に実行します。

- `Get-Command freehand -All` · `freehand --version`
- `freehand update --check` · `freehand update` · `freehand update --rollback`

データを残して PATH から削除:

- ZIP: `.\uninstall.ps1`
- `fhw-stable`: `.\install-runtime.ps1 -RemoveFromPath`

[CLI](docs/usage.md) · [Web](docs/web-ui.md) · [Desktop · experimental](desktop/README.md)

## ロードマップ

より見やすい TUI。Windows になじむデスクトップアプリ。使い慣れた作業スタイルを、ほかの OS にも。

<a id="support"></a>

## 開発者と支援

**whiteengineer** · <rezidento.666@gmail.com>

**dedengineer** · <wifidead@gmail.com>

寄付は任意です。送金前にネットワークとアドレスを確認してください。

| Asset | Network | Address |
| --- | --- | --- |
| ETH | Ethereum | `0x7C655F3F80d0990a299b987a668a3EE7146622d2` |
| BTC | Bitcoin | `bc1qwz4wmgzhwqh7xaqaa7dcpcpml293zn0mmwdr54` |
| USDT | TRON (TRC-20) | `TMN9aEwK6csVHeVpxN3fJsn1ESGXW5wz65` |
