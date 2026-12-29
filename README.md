![GAD SDLC, self-hosted open-source AI software factory](welcome.png)

![Команда и режимы работы](people.png)

![Работа с одного и нескольких устройств](sessions.png)

![Сервисы и данные проекта](services.png)

![Этапы истории, действия и артефакты](workflow.png)

## Запуск

```bash
git clone https://github.com/AlexDemure/gadsdlc.git && cd gadsdlc && ./install.sh
```

| Требование | Значение |
| --- | --- |
| Хост | Linux x86_64, Git, systemd с пользовательской сессией, Docker Compose v2 с поддержкой `include` |
| Утилиты | Bash, Git, curl, jq, OpenSSL, flock, sha256sum |
| Сеть | Интернет для установки, локальные порты `59000` и `59080–59091` |
| Публикация | Перед внешним доступом настройте HTTPS, адреса возврата OAuth и смените начальные пароли |

### Первый вход

| Шаг | Где | Что сделать |
| --- | --- | --- |
| 1 | Терминал установки | Дождитесь завершения установки. Первый вход с логином `manager` и паролем `manager` |
| 2 | [Workspace](http://workspace.gad.localhost:59089/) | Введите логин и пароль в Authentik. Откроется панель приложений |
| 3 | [GitLab](http://gitlab.gad.localhost:59080/users/sign_in) | Выберите Authentik и откройте проект `small-team/fieldnotes` |
| 4 | [Kaneo](http://kaneo.gad.localhost:59085/) | Continue with SSO, затем Small Team и Fieldnotes |
| 5 | [Coder](http://coder.gad.localhost:59081/workspaces) | OpenID Connect, затем cowork или development-small-team. В терминале запустите `codex` или `opencode` |
| 6 | [MCPHub](http://hub.gad.localhost:59086/) | Continue with OIDC. Разрешения внешних подключений выдаёт владелец учётной записи |

| Участник | Логин | Пароль | Область работы |
| --- | --- | --- | --- |
| Менеджер | `manager` | `manager` | Требования, приёмка и выпуск |
| Разработчик | `developer` | `developer` | Проектирование, сервер и интерфейс |
| Тестировщик | `tester` | `tester` | Проверки и ревью |
| Дизайнер | `designer` | `designer` | Макеты и прототипы |

### Приложения

| Открыть | Назначение | Первый вход |
| --- | --- | --- |
| [Authentik](http://authentik.gad.localhost:59000/if/user/) | Профиль и приложения | Учётная запись команды |
| [Happier](http://happier.gad.localhost:59082/) | Диалоги и устройства | Continue with Authentik. Для работы нужен подключённый агент |
| [Wiki.js](http://workspace.gad.localhost:59089/) | Техническая документация | Карточка Wiki.js на панели открывает адрес SSO этой установки |
| [Seafile](http://seafile.gad.localhost:59084/oauth/login/) | Файлы команды | Authentik |
| [ExcaliSelf](http://draw.gad.localhost:59091/) | Доска для схем | Continue with Authentik |
| [Termix](http://termix.gad.localhost:59090/plugin-api/sso/start) | SSH-подключения | Authentik, затем добавьте свой сервер |
| [CLIProxyAPI](http://cliproxy.gad.localhost:59088/management.html) | Провайдеры моделей | Оператор копирует ключ на карточке CLIProxyAPI в Workspace и вставляет в Management Key |
| [Apprise](http://apprise.gad.localhost:59087/cfg) | Настройка уведомлений | Доступ оператора через Authentik |

## Как устроены инструкции


| Где менять внутри режима | Для чего | Что указать |
| --- | --- | --- |
| `AGENTS.md` | Порядок работы | Как распознать запрос, с чего начать, когда остановиться и что передать следующему исполнителю |
| `configuration/access.json` | Доступ к режиму | Логины активных участников. Один сотрудник может работать в обоих режимах |
| `roles/*.md` | Обязанности роли | Какие материалы прочитать, что проверить и какой результат оставить. В Cowork действует `member.md` |
| `skills/<имя>/SKILL.md` | Действия агента | Когда применять навык, какие данные собрать, как проверить результат. Например, `interview` применяется при старте сбора требований |
| `configuration/team.json` | Назначение задач | В Development задайте `login`, метки Kaneo в `tags` и подтверждённый Telegram username без знака @ в `telegram` |
| `configuration/connections/project.json` | Границы проекта | Репозиторий и ветка GitLab, раздел Wiki и библиотека Seafile. ID Kaneo подставляет установщик |
| `configuration/connections/notifications.json` | Получатель событий | Имя маршрута, имя файла с токеном и ID группы |
| `tools/*.md` | Правила работы с сервисом | Какие карточки, файлы и ссылки читать или менять. В `kaneo.md` описаны статусы, назначения и архив |
| `standards/acceptance.md` | Приёмка | Что подтверждает готовность этапа и чьё решение требуется |
| `templates/` | Формат результата | `wiki-page.md` задаёт структуру страницы, `wiki-example.md` показывает заполнение, `release.md` задаёт описание выпуска |

| Каталог режима | Назначение |
| --- | --- |
| `factories/cowork/` | Личные задачи |
| `factories/small/team/development/` | Проект Fieldnotes |

### Команда и инфраструктура

| Файл от корня репозитория | Что указать |
| --- | --- |
| `configuration/users.json` | Уникальные `login` и `email`, имя `name`, признак активности `active` |
| `configuration/corporate.json` | VPN и Exchange. По умолчанию выключены. При включении заполните таблицу ниже и повторите `./install.sh`. |
| `configuration/access.json` | Приложения Authentik в `local` и логин оператора в `operator` |
| `/workspace/gitlab` | Общие исходники только для чтения. Файловый хук GitLab обновляет основную ветку для всех рабочих мест. Для правок создайте личную рабочую копию |
| `configuration/projects.json` | Репозитории в формате `группа/подгруппа/проект` |
| `services/development/gitlab/configuration/access.json` | Группы GitLab и соответствия логинов. В small-team у manager роль Owner, у остальных участников Maintainer. После входа открывается список групп |
| `webserver/configuration/links.json` | Раздел, название, описание, поддомен, порт, путь и при необходимости признак `operator` |
| `services/<раздел>/<сервис>/` | Настройки контейнера, подключения и начальной настройки сервиса |
| `installation/local/override.yaml` | Локальная сеть, адреса возврата SSO и обратный прокси |
| `services/development/kaneo/board.json` | Команда, владелец, проект, код и колонки доски |
| `services/workspace/coder/configuration/template.json` | Шаблон агента Coder. Среды создаются по спискам доступа режимов |
| `webserver/configuration/lessons.json` | Раздел, название урока, действия и команды |
| `webserver/configuration/icons.json` | Логотипы клиентов и сервисов |
| `webserver/videos/` | MP4 и WebM для уроков установки и режимов |

### Корпоративный доступ

| Поле в `configuration/corporate.json` | Значение |
| --- | --- |
| `enabled`, `name`, `users` | `true`, название организации и список логинов Workspace. Карточка видна только активным участникам списка. |
| `gateway`, `authGroup` | Хост AnyConnect без схемы, группа входа или пустая строка. Нужны Linux, `/dev/net/tun` и вход по паролю без интерактивного MFA. |
| `domain`, `exchangeUrl` | Почтовый домен и HTTPS-адрес EWS с Basic Auth. Проверка запрашивает только ID папки входящих через VPN. |
| `mailUrl`, `calendarUrl` | HTTPS-ссылки для браузера. Туннель действует на сервере. |
| Вход | После SSO введите корпоративный логин и пароль в карточке организации. Сначала подключается VPN, затем проверяется Exchange. |
| Хранение | Пароль после проверки сохраняется в закрытом файле тома VPN сотрудника без шифрования. Для удаления отключите учётную запись в карточке до исключения из списка. |
| Рабочее место | Для корпоративного запроса используйте `curl --config ~/.config/workspace/vpn.curl`. Остальной трафик идёт напрямую. |


### Модели

| Подключение | Что указать |
| --- | --- |
| Личная подписка | В терминале Coder выполните `codex login --device-auth` или `opencode auth login`. Подтвердите доступ у провайдера |
| Общий сервер | В `configuration/models.json` задайте `baseUrl` с адресом OpenAI-совместимого API, доступным из контейнера, и `models` со списком ID моделей. Первая модель станет основной |
| Ключ провайдера | Запишите имя файла в `keyFile`, сам ключ в `.site/providers/<имя>`. Для сервера без авторизации оставьте `null` |
| Применение | Повторите `./install.sh`. Для Codex нужен Responses API. Без настроенного провайдера установщик не подключает платные модели |

### Telegram

| Шаг | Где | Что настроить |
| --- | --- | --- |
| 1 | Группа Telegram | Включите темы и дайте боту право управления темами и отправки сообщений |
| 2 | `.site/notify/bot` | Сохраните только токен бота в закрытом файле с правами `600` |
| 3 | `configuration/connections/notifications.json` в Development | Задайте `route` равным `fieldnotes`, `recipient` равным `bot` и `chatId` строкой с ID группы, начинающимся с `-100` |
| 4 | `configuration/team.json` в Development | Заполните `telegram` для упоминаний. Если соответствие неизвестно, оставьте `null` |
| 5 | `./install.sh` | Применить настройки и подключить инструменты Apprise к обоим агентам Development |

## Управление

| Команда | Результат |
| --- | --- |
| `./install.sh` | Установка или применение изменений из текущего каталога |
| `./install.sh --check` | Проверка конфигурации Compose после установки |
| `./install.sh --status` | Состояние контейнеров основного стека |
| `./install.sh --stop` | Остановка с сохранением данных |
