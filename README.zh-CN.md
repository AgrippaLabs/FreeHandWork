# FreeHandWork

[English](README.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) ·
[한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md)

![FreeHandWork](docs/assets/fhw.svg)

**独立社区分支，在 Windows 上直接使用 PowerShell，无需 WSL 或 Git Bash。**

[Microsoft FreeHand](https://github.com/microsoft/FreeHand) · Windows: PowerShell · Linux / macOS: Bash

网页终端使用 ConPTY，支持 Unicode 输入，并通过 Job Objects 管理进程。

**[下载稳定版 (ZIP)](https://github.com/AgrippaLabs/FreeHandWork/archive/refs/heads/fhw-stable.zip)**

[v0.1.6-fhw.4 · Windows Community Preview](docs/releases/0.1.6-fhw.4.md)

> 请选择普通安装或可更新安装，无需同时安装。若 WinGet 提示安装缺失组件，输入 `y` 同意，按回车取消。

## 从源码安装

Windows 10 (1809+) / 11 · Python 3.12 · PowerShell 5.1 / 7

在本仓库的 Code 菜单下载 ZIP 并解压。在包含 install.ps1 的目录打开 PowerShell，先检查脚本再执行。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
.\.venv\Scripts\freehand.exe --version
```

重新打开 PowerShell，在可信项目中运行以下命令。安装程序将启动器加入用户 PATH。

> 命令使用当前用户的权限。项目代码和命令输出可能会发送给模型提供商。

```powershell
freehand login
freehand
```

- 继续上次会话: `freehand -c`
- 浏览器界面: `freehand web`
- 退出: `/quit`

这是社区预览版，不是 Microsoft 官方发行版。PyPI 的 freehand-ai 是上游软件。

[安装与卸载](docs/windows.md) · [架构](docs/fhw.md) · [本地测试 (Windows 10)](docs/windows10-validation.md) ·
[Desktop (Node 22.12+)](desktop/README.md) · [MIT](LICENSE)

## `/go 2.2` · Intelligent AUTO

`/go 检查构建`

<table>
<tr>
<td width="50%"><strong>选择任务</strong><br><code>/go queue</code></td>
<td width="50%"><strong>回答问题</strong><br><code>/go answer …</code></td>
</tr>
<tr>
<td width="50%"><strong>设置限额</strong><br><code>/go budget</code></td>
<td width="50%"><strong>检查结果</strong><br><code>/go status</code></td>
</tr>
</table>

开发分支。启动或恢复任务可能会产生费用。
[使用指南](docs/go.md) · `/go pause` · `/go resume` · `/go renew`

[更新和回滚 · Windows CLI](docs/updates.md)

## 更新与回滚

Python 3.12 (`py.exe`) · Git · uv

在已检查的 ZIP 解压目录中安装 AgrippaLabs 的 `fhw-stable` 版本。

```powershell
$url = 'https://github.com/AgrippaLabs/FreeHandWork.git'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install-runtime.ps1 -Source $url -AddToPath
```

重新打开 PowerShell，确认启动器路径。按需分别检查更新、安装更新或回滚到上一个本地版本。

- `Get-Command freehand -All` · `freehand --version`
- `freehand update --check` · `freehand update` · `freehand update --rollback`

从 PATH 中移除，保留数据:

- ZIP: `.\uninstall.ps1`
- `fhw-stable`: `.\install-runtime.ps1 -RemoveFromPath`

[CLI](docs/usage.md) · [Web](docs/web-ui.md) · [Desktop · experimental](desktop/README.md)

## 路线图

更清晰的 TUI，更贴合 Windows 使用习惯的桌面应用，让熟悉的工作方式延伸到更多操作系统。

<a id="support"></a>

## 开发者与支持

**whiteengineer** · <rezidento.666@gmail.com>

**dedengineer** · <wifidead@gmail.com>

捐赠完全自愿。转账前请核对网络和地址。

| Asset | Network | Address |
| --- | --- | --- |
| ETH | Ethereum | `0x7C655F3F80d0990a299b987a668a3EE7146622d2` |
| BTC | Bitcoin | `bc1qwz4wmgzhwqh7xaqaa7dcpcpml293zn0mmwdr54` |
| USDT | TRON (TRC-20) | `TMN9aEwK6csVHeVpxN3fJsn1ESGXW5wz65` |
