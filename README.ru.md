# FreeHandWork

[English](README.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) ·
[한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md)

![FreeHandWork — Windows, PowerShell и ConPTY](docs/assets/fhw.svg)

**Работайте с кодом в привычном терминале Windows.** Попросите агента разобраться в проекте,
внести изменения или запустить тесты. Команды выполняются в PowerShell без WSL и Git Bash.

FHW — независимый форк [Microsoft FreeHand](https://github.com/microsoft/FreeHand).
Та же команда `freehand`, совместимый формат сессий и тот же принцип: решения принимает модель.

[Быстрый старт](#start) · [Обновления](#updates) · [Проверки Windows 10](docs/windows10-validation.md) ·
[Архитектура](docs/fhw.md) · [Поддержать](#support)

> **Предварительный выпуск из исходников.** Для Windows 10 (1809+) и Windows 11.
> Локально проверен Windows 10. Сборки Desktop не распространяются.

**[Скачать стабильную версию (ZIP)](https://github.com/AgrippaLabs/FreeHandWork/archive/refs/heads/fhw-stable.zip)**

[v0.1.6-fhw.4 · Windows Community Preview](docs/releases/0.1.6-fhw.4.md)

<a id="start"></a>

## Выберите способ установки

> Установщик проверяет Python, а для управляемой установки — также Git и uv. Если чего-то не хватает,
> он предложит установку через WinGet. Введите `y` для согласия. Enter отменяет установку.
> Без WinGet установите указанные программы вручную и откройте новое окно PowerShell.
> Для отдельных программ Windows может запросить права администратора.

**Попробовать из ZIP** — инструкция ниже. **Получать обновления** — сразу перейдите к
[установке через Git](#updates). Не устанавливайте оба варианта в одну папку.

## Запуск из исходников

Нужны Windows 10 версии 1809 или новее либо Windows 11, Python 3.12 и PowerShell 5.1 или 7.
Git пригодится для клонирования и отмены изменений. Локальные проверки форка выполнены на Windows 10.

Скачайте **Code → Download ZIP** и распакуйте архив или клонируйте этот репозиторий по ссылке из меню **Code**.
Откройте PowerShell в папке с `install.ps1`. Изучите скрипт перед запуском. Права администратора не нужны.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
.\.venv\Scripts\freehand.exe --version
```

Установщик создаёт `.venv` и добавляет папку запуска в пользовательский `PATH`. Не перемещайте рабочую папку.
Откройте новое окно PowerShell. Если FreeHand уже установлен, проверьте `Get-Command freehand -All`.

> Это предварительная версия из исходников. Пакет `freehand-ai` на PyPI и релизы Microsoft не устанавливают FHW.
> Проверенного публичного установщика Desktop для этого форка пока нет.

## Первая сессия

Перейдите в доверенный проект. Агент выполняет команды с вашими правами и может менять файлы.
Исходный код и вывод команд могут передаваться поставщику модели. [Подробнее](docs/security.md)

```powershell
freehand login
freehand
```

Пример первого запроса:

> Найди тест отмены команды, объясни, что он проверяет, и укажи файл. Ничего не изменяй.

Внутри FreeHand выполните `!$PSVersionTable.PSVersion`, чтобы проверить оболочку. Для выхода введите `/quit`.

| Задача | Команда в PowerShell |
| --- | --- |
| Продолжить последнюю сессию в этой папке | `freehand -c` |
| Открыть локальный веб-интерфейс | `freehand web` |
| Посмотреть команды MCP | `freehand mcp --help` |
| Запустить ACP для редактора | `freehand acp` |

## `/go 2.2` · Intelligent AUTO

`/go Проверь сборку`

<table>
<tr>
<td width="50%"><strong>Выбор задачи</strong><br><code>/go queue</code></td>
<td width="50%"><strong>Ответ на вопрос</strong><br><code>/go answer …</code></td>
</tr>
<tr>
<td width="50%"><strong>Настройка лимитов</strong><br><code>/go budget</code></td>
<td width="50%"><strong>Проверка результата</strong><br><code>/go status</code></td>
</tr>
</table>

Ветка разработки. Запуск и продолжение задачи могут повлечь расходы.
[Руководство](docs/go.md) · `/go pause` · `/go resume` · `/go renew`

<details>
<summary>Команды <code>/go</code></summary>

```text
/go Проверь сборку и исправь ошибки
/go --profile economy Проверь документацию
/go --budget manual --steps 12 --tokens 80000 Проверь тесты
```

| Команда | Действие |
|---|---|
| `/go` | Открыть меню в терминале или показать состояние |
| `/go status` | Показать цель, расход и причину остановки |
| `/go budget` | Проверить лимиты и расход |
| `/go budget auto economy` | Выбрать экономичный профиль |
| `/go budget --total-tokens 500000` | Задать общий потолок, не прибавку |
| `/go pause` | Приостановить без отката изменений |
| `/go resume` | Продолжить с оставшимся бюджетом |
| `/go edit <цель>` | Изменить цель остановленной задачи, затем запустить вручную |
| `/go confirm` | Принять отчёт без запроса к модели |
| `/go cancel` | Отменить остановленную задачу и сохранить в истории |
| `/go clear` | Удалить задачу и резервные копии, но не чат |
| `/go history` | Показать историю задач |
| `/go history show N` | Просмотреть запись N |
| `/go history copy N` | Запустить или отложить копию задачи N |
| `/go history delete N` | Удалить запись N из истории |
| `/go recover` | Восстановить утраченное или повреждённое состояние |
| `/go accept-next` | Принять отчёт и начать отложенную задачу |
| `/go replace` | Отменить предыдущую и начать отложенную задачу |
| `/go start-next` | Начать отложенную после приёмки или отмены |
| `/go discard-next` | Убрать только отложенную цель |
| `/go accept-source` | Принять проверенную смену источника оплаты |
| `/go help` | Показать справку |

</details>

<a id="updates"></a>

## Установка с обновлениями

В распакованном ZIP проверьте установщик. Команды ниже используют ветку `fhw-stable` AgrippaLabs.
Нужны Git, Python 3.12 с `py.exe` и uv. При отсутствии Git не нужно сначала клонировать проект.

```powershell
$url = 'https://github.com/AgrippaLabs/FreeHandWork.git'
$root = Join-Path $env:LOCALAPPDATA 'FreeHandWork-Runtime'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install-runtime.ps1 -Root $root -Source $url -AddToPath
& "$root\bin\freehand.cmd" --version
```

Откройте новое окно PowerShell. Убедитесь, что первым найден `FreeHandWork-Runtime`, а версия содержит
`FreeHandWork` и идентификатор сборки. Затем выполните `freehand login` и `freehand` в папке проекта.

```powershell
Get-Command freehand -All
freehand --version
```

| Действие | Команда |
| --- | --- |
| Проверить новую сборку без установки | `freehand update --check` |
| Установить проверенную локально сборку, затем перезапустить CLI | `freehand update` |
| Вернуться к предыдущей локальной сборке без сети | `freehand update --rollback` |

Канал — ветка `fhw-stable`, не `main`, PyPI или GitHub Releases. У каждой сборки своё окружение.
Откат не затрагивает данные и доступен после первого обновления. `build unmanaged` означает установку без канала.
[Восстановление и удаление](docs/updates.ru.md) · [Windows](docs/windows.ru.md) · [English](docs/windows.md)

## Удаление из PATH

В исходной папке выполните `.\uninstall.ps1` для обычной установки или
`.\install-runtime.ps1 -RemoveFromPath` для управляемой. Данные сессий сохраняются.

## Что добавляет FHW

- PowerShell 7 с переходом на встроенный PowerShell 5.1, если подходящей версии 7 нет.
- Управление деревом процессов через Win32 Job Objects. Штатный выход сохраняет намеренно запущенные фоновые задачи.
- Веб-терминал ConPTY, вставка Unicode и текстовый логотип для консолей с ограниченным набором символов.
- Повтор атомарной записи при кратковременной блокировке файла сессии.

Какие команды выполнять и что сохранять в контексте, по-прежнему решает модель.

## Документация

[CLI](docs/usage.md) · [Настройки](docs/config.md) · [Web](docs/web-ui.md) · [ACP](docs/acp.md) ·
[Сборка Desktop](desktop/README.md) (Node 22.12+) · [Помощь](SUPPORT.md) · [Участие](CONTRIBUTING.md)

Независимый проект сообщества, а не официальный выпуск Microsoft. Основа —
[Microsoft FreeHand](https://github.com/microsoft/FreeHand/tree/e4bfb39).
Имена пакета и CLI сохранены для совместимости.
[Лицензия MIT](LICENSE) · [Компоненты](THIRD_PARTY_NOTICES.md) · [Безопасность](SECURITY.md)

## Дорожная карта

Больше ясности в TUI. Desktop, который ощущается родным для Windows.
Привычный ритм работы и на других операционных системах.

<a id="support"></a>

## Разработчики и поддержка

**whiteengineer** · <rezidento.666@gmail.com>

**dedengineer** · <wifidead@gmail.com>

Если FHW полезен вам, поддержать разработчиков можно добровольным переводом. Сверьте адрес и сеть.

| Asset | Network | Address |
| --- | --- | --- |
| ETH | Ethereum | `0x7C655F3F80d0990a299b987a668a3EE7146622d2` |
| BTC | Bitcoin | `bc1qwz4wmgzhwqh7xaqaa7dcpcpml293zn0mmwdr54` |
| USDT | TRON (TRC-20) | `TMN9aEwK6csVHeVpxN3fJsn1ESGXW5wz65` |
