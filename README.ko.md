# FreeHandWork

[English](README.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) ·
[한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md)

![FreeHandWork](docs/assets/fhw.svg)

**WSL이나 Git Bash 없이 Windows에서 PowerShell을 사용하는 독립 커뮤니티 포크입니다.**

[Microsoft FreeHand](https://github.com/microsoft/FreeHand) · Windows: PowerShell · Linux / macOS: Bash

ConPTY 웹 터미널, 유니코드 입력과 Job Objects 기반 프로세스 관리.

**[안정 버전 다운로드 (ZIP)](https://github.com/AgrippaLabs/FreeHandWork/archive/refs/heads/fhw-stable.zip)**

[v0.1.6-fhw.4 · Windows Community Preview](docs/releases/0.1.6-fhw.4.md)

> ZIP 또는 관리형 설치 중 하나를 선택하세요. WinGet 설치에 동의하면 `y`, 취소하려면 Enter를 누르세요.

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

## `/go 2.2` · Intelligent AUTO

`/go 빌드를 확인해 줘`

<table>
<tr>
<td width="50%"><strong>작업 선택</strong><br><code>/go queue</code></td>
<td width="50%"><strong>질문에 답하기</strong><br><code>/go answer …</code></td>
</tr>
<tr>
<td width="50%"><strong>한도 설정</strong><br><code>/go budget</code></td>
<td width="50%"><strong>결과 검토</strong><br><code>/go status</code></td>
</tr>
</table>

개발 브랜치입니다. 작업 시작 또는 재개 시 비용이 발생할 수 있습니다.
[안내서](docs/go.md) · `/go pause` · `/go resume` · `/go renew`

[업데이트 및 롤백 · Windows CLI](docs/updates.md)

## 업데이트와 롤백

Python 3.12 (`py.exe`) · Git · uv

검토한 ZIP 폴더에서 AgrippaLabs의 `fhw-stable` 버전을 설치하세요.

```powershell
$url = 'https://github.com/AgrippaLabs/FreeHandWork.git'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install-runtime.ps1 -Source $url -AddToPath
```

PowerShell을 다시 열고 실행 경로를 확인하세요. 업데이트 확인, 적용, 이전 버전 복구는 각각 실행합니다.

- `Get-Command freehand -All` · `freehand --version`
- `freehand update --check` · `freehand update` · `freehand update --rollback`

데이터를 유지하고 PATH에서 제거:

- ZIP: `.\uninstall.ps1`
- `fhw-stable`: `.\install-runtime.ps1 -RemoveFromPath`

[CLI](docs/usage.md) · [Web](docs/web-ui.md) · [Desktop · experimental](desktop/README.md)

## 로드맵

더 읽기 쉬운 TUI, Windows에 자연스럽게 어울리는 데스크톱 앱, 다른 운영체제에서도 익숙한 작업 흐름.

<a id="support"></a>

## 개발자와 후원

**whiteengineer** · <rezidento.666@gmail.com>

**dedengineer** · <wifidead@gmail.com>

후원은 선택 사항입니다. 송금 전 네트워크와 주소를 확인하세요.

| Asset | Network | Address |
| --- | --- | --- |
| ETH | Ethereum | `0x7C655F3F80d0990a299b987a668a3EE7146622d2` |
| BTC | Bitcoin | `bc1qwz4wmgzhwqh7xaqaa7dcpcpml293zn0mmwdr54` |
| USDT | TRON (TRC-20) | `TMN9aEwK6csVHeVpxN3fJsn1ESGXW5wz65` |
