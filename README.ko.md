# FreeHandWork

[English](README.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) ·
[한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md)

![FreeHandWork](docs/assets/fhw.svg)

[업데이트 및 롤백 · Windows CLI](docs/updates.md)

**WSL이나 Git Bash 없이 Windows에서 PowerShell을 사용하는 독립 커뮤니티 포크입니다.**

[Microsoft FreeHand](https://github.com/microsoft/FreeHand) · Windows: PowerShell · Linux / macOS: Bash

## 소스에서 설치

Windows 10 (1809+) / 11 · Python 3.12 · PowerShell 5.1 / 7

Code 메뉴에서 ZIP을 받아 압축을 풉니다. install.ps1이 있는 폴더에서 PowerShell을 열고 스크립트를 검토합니다.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
.\.venv\Scripts\freehand.exe --version
```

설치 프로그램은 사용자 PATH에 실행 경로를 추가합니다. 새 PowerShell에서 신뢰하는 프로젝트로 이동하세요.

> 명령은 사용자 권한으로 실행되며 코드와 출력이 모델 제공업체에 전송될 수 있습니다.

```powershell
freehand login
freehand
```

- 세션 이어가기: `freehand -c`
- 브라우저: `freehand web`
- 종료: `/quit`

Microsoft 공식 배포판이 아닙니다. PyPI의 freehand-ai는 원본 프로젝트입니다.

[설치 및 제거](docs/windows.md) · [설계](docs/fhw.md) · [로컬 검증 (Windows 10)](docs/windows10-validation.md) ·
[Desktop (Node 22.12+)](desktop/README.md) · [MIT](LICENSE)

## 로드맵

더 읽기 쉬운 TUI, Windows에 자연스럽게 어울리는 데스크톱 앱, 다른 운영체제에서도 익숙한 작업 흐름.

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
