# FreeHandWork на Windows

[Обновление и откат CLI](updates.ru.md) — отдельный способ установки.

[Обзор](../README.ru.md) · [English](windows.md) · [Результаты тестирования](windows10-validation.md)

## Запуск без изменения PATH

Установите Python 3.12. Скачайте исходный код **этого форка**, а не пакет FreeHand из PyPI.
В каталоге с `pyproject.toml` выполните:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
$fh = (Resolve-Path .\.venv\Scripts\freehand.exe).Path
$env:FREEHAND_HOME = Join-Path $env:LOCALAPPDATA 'FreeHandWork'
& $fh --version
```

Перейдите в каталог проекта, которому доверяете, и в этом же окне выполните `& $fh login`, затем `& $fh`.
Переменная `FREEHAND_HOME` отделяет настройки и сессии от обычного FreeHand. Для повторного запуска в новом окне
снова задайте её и путь `$fh`. Если переменную не задавать, обе установки используют `%USERPROFILE%\.freehand`.
Не открывайте одну сессию одновременно двумя копиями программы.

## Установка команды freehand

Если хотите запускать агент из любого каталога, вместо ручной установки используйте `install.ps1`.
Он создаст окружение в папке проекта и зарегистрирует `scripts\windows` в пользовательском `PATH`.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

Откройте новую консоль и выполните `Get-Command freehand -All`. Если первым указан другой клон, используйте
полный путь к нужной программе. Для обновления получите свежий код этой ветки и повторите установку.

## Что проверить без модели

Внутри FreeHand введите `!Write-Output 'Привет, ёжик'`, затем `!$PSVersionTable.PSVersion`.
Команду `!Start-Sleep -Seconds 30` можно прервать через Ctrl+C. Для выхода используйте `/quit`.
Не отправляйте секреты: вывод локальных команд с одним `!` может попасть в следующий запрос модели.

- Если выбрана 5.1 вместо 7, проверьте `Get-Command pwsh -All`. Общий псевдоним WindowsApps пропускается.
- Для отображения символов используйте Cascadia Mono в Windows Terminal. В Console Host возможен текстовый логотип.
- `freehand web` открывает веб-интерфейс, `freehand -c` продолжает последнюю сессию в текущей папке.
- Linux и macOS используют Bash. Эта версия локально проверена только на Windows 10.

## Удаление

В каталоге установки выполните:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1
```

Скрипт удалит запись этого клона из пользовательского `PATH` и локальную `.venv`. Ключ `-KeepEnvironment`
сохраняет окружение. Исходники, настройки и сессии остаются на диске.
