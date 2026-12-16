# FreeHandWork

[English](README.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) ·
[한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md)

![FreeHandWork](docs/assets/fhw.svg)

[更新和回滚 · Windows CLI](docs/updates.md)

**独立社区分支，在 Windows 上直接使用 PowerShell，无需 WSL 或 Git Bash。**

[Microsoft FreeHand](https://github.com/microsoft/FreeHand) · Windows: PowerShell · Linux / macOS: Bash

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

## 路线图

更清晰的 TUI，更贴合 Windows 使用习惯的桌面应用，让熟悉的工作方式延伸到更多操作系统。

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
