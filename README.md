![GAD SDLC — AI Software Factory. Self-hosted · Open-source · No-code workflows](welcome.png)

<p align="center"><a href="#быстрый-старт"><strong>Быстрый старт</strong></a>　·　<a href="#первый-вход">Первый вход</a>　·　<a href="#сервисы">Сервисы</a>　·　<a href="#настройка">Настройка</a>　·　<a href="#управление">Управление</a></p>

![Команда и режимы работы. Менеджер, разработчик, тестировщик и дизайнер подключаются к общей ИИ-фабрике через SSO](people.png)

![Сессия на телефоне и компьютере. Подключение к работающему агенту и передача контекста между Codex и OpenCode](sessions.png)

![Инструменты и данные. Authentik, Coder и MCPHub связывают личную среду с GitLab, Kaneo, Wiki.js и Seafile](services.png)

![Разработка и выпуск релиза. В Kaneo фиксируют требования и план. В GitLab разработчик открывает MR, ревьюер оставляет заключение. Слияние требует явного решения человека. По принятым изменениям публикуют релиз](workflow.png)

## Быстрый старт

**Локальное демо** · 4 участника · 1 проект Fieldnotes · 2 режима работы

| Среда | Что потребуется |
| --- | --- |
| Система | Linux x86-64, UID 1000 для MCPHub |
| Контейнеры | Docker и Compose v2.24.4+ или v5 |
| Терминал | Bash, Git, curl, jq, openssl, flock |

### Запустить демо

```bash
git clone https://github.com/AlexDemure/gadsdlc.git &&
cd gadsdlc &&
./install.sh --demo
```

Дождитесь строки `GAD SDLC` с адресом портала. Оставьте терминал открытым до первого входа.

**[Открыть портал](http://localhost:59089/)  ·   [Перейти в GitLab](http://gitlab.gad.localhost:59080/)  ·   [Открыть Coder](http://coder.gad.localhost:59081/)**

## Первый вход

### Выбрать участника

| Роль | Логин | Пароль |
| --- | --- | --- |
| Менеджер | `manager` | Из строки `manager` в терминале |
| Разработчик | `developer` | Из строки `developer` |
| Тестировщик | `tester` | Из строки `tester` |
| Дизайнер | `designer` | Из строки `designer` |

Пароли создаются на вашем ПК. Если закрыли терминал, повторите запуск из каталога проекта.

```bash
./install.sh --demo
```

### Войти через Authentik

| Шаг | Что открыть | Что сделать |
| :---: | --- | --- |
| 1 | [GitLab](http://gitlab.gad.localhost:59080/users/sign_in) | Нажмите **authentik**. |
| 2 | Форма Authentik | Введите `manager`, затем пароль из той же строки терминала. |
| 3 | [Задание Fieldnotes](http://gitlab.gad.localhost:59080/small-team/fieldnotes/-/blob/main/docs/story.md) | Откройте описание фильтра заметок и критерии приёмки. |
| 4 | [Coder](http://coder.gad.localhost:59081/) | В том же браузере выберите **OpenID Connect**. |

Для одновременной работы под двумя логинами откройте второй профиль браузера.

## Сервисы

Ссылки открываются на компьютере, где запущено демо.

| Работа | Приложение | Первое действие |
| --- | --- | --- |
| Доступ | [Authentik](http://authentik.gad.localhost:59000/) | Проверить текущую учётную запись |
| Проект | [GitLab](http://gitlab.gad.localhost:59080/small-team/fieldnotes) | Открыть репозиторий Fieldnotes |
| Задачи | [Kaneo](http://kaneo.gad.localhost:59085/) | Войти через OAuth и создать доску |
| Документация | [Wiki.js](http://wiki.gad.localhost:59083/) | Войти через Authentik и проверить права редактора |
| Файлы | [Seafile](http://seafile.gad.localhost:59084/) | Выбрать корпоративный вход и создать библиотеку |
| Рабочая среда | [Coder](http://coder.gad.localhost:59081/) | Подключить шаблон среды |
| Сессии | [Happier](http://happier.gad.localhost:59082/) | Привязать CLI к своему серверу Happier |
| Инструменты агентов | [MCPHub](http://hub.gad.localhost:59086/) | Подключить MCP-серверы и настроить права |

## Настройка

### Команда и проект

| Задача | Файл |
| --- | --- |
| Добавить сотрудника или задать `"active": false` | [Сотрудники](configuration/users.json) |
| Зарегистрировать проект и выдать доступ | [Проекты](configuration/projects.json) · [Группы GitLab](services/development/gitlab/configuration/access.json) |
| Назначить режимы работы | [Cowork](factories/cowork/configuration/access.json) · [Development](factories/small/team/development/configuration/access.json) |
| Привязать доску, раздел Wiki.js и библиотеку Seafile | [Подключения проекта](factories/small/team/development/configuration/connections/project.json) |
| Изменить карточки и адреса портала | [Каталог сервисов](webserver/configuration/links.json) |
| Настроить уведомления | [Маршрут Bento](integrations/releases/route.yaml) |

Примените изменения и переподключите профили. При отключении сотрудника отзовите его активные сессии и токены.

```bash
./install.sh
```

### Фабрики и агенты

| Что настроить | Где изменить |
| --- | --- |
| Правила работы | [Cowork](factories/cowork/AGENTS.md) · [Development](factories/small/team/development/AGENTS.md) |
| Процесс разработки | [Роли](factories/small/team/development/roles) · [Навыки](factories/small/team/development/skills) · [Шаблоны](factories/small/team/development/templates) |
| Оформление схем | [Инструкция](factories/small/team/development/skills/diagrams/SKILL.md) · [HTML с четырьмя макетами](factories/small/team/development/skills/diagrams/assets/diagram.html) |
| Codex CLI | Авторизуйтесь в удалённой среде через командную или личную подписку |
| OpenCode | Укажите адрес вместо `FACTORY_INFERENCE_URL` и идентификаторы моделей в [конфигурации](services/workspace/happier/configuration/opencode.json) |

### Удалённая работа

Установщик готовит восемь профилей агентов. Для работы с моделью создайте в Coder среду с постоянным хранилищем, установите Happier CLI и выбранный агент.

**Профиль сотрудника** · Подключите один каталог только для чтения в `/home/node/.agents`.

```text
.site/profiles/<логин>/cowork
.site/profiles/<логин>/development-small-team
```

Используйте `instructions.md` из профиля в качестве `AGENTS.md` в `/home/node/.codex` и `/home/node/.config/opencode`.

| Клиент | Подключение |
| --- | --- |
| Happier | Настройте свой relay с HTTPS. Выберите машину и рабочую папку. |
| Orca | Добавьте хост Coder в **Settings → SSH**. |
| VS Code и Cursor | Подключитесь через **Remote SSH** и откройте ту же папку. |

**Продолжить разговор** · Выполните в терминале удалённой среды.

```bash
happier attach
```

При смене агента и для OpenCode через Custom ACP используйте запись задачи в `/workspace/personal/knowledge/task-<номер>/context.md`. У каждого режима свой личный каталог.

## Управление

**Проверить сервисы и конфигурацию**

```bash
./install.sh --status
./install.sh --check
```

**Остановить с сохранением данных**

```bash
./install.sh --stop
```

**Запустить повторно**

```bash
./install.sh
```

### Если страница не открывается

| Что проверить | Ожидаемое значение |
| --- | --- |
| Адреса `*.gad.localhost` | `127.0.0.1` |
| Порты | Портал `59089`, Authentik `59000`, приложения `59080–59086` |

```bash
docker logs --tail 50 gadsdlc-gitlab-1
```

### Перед подключением команды

- **Вход.** В локальном демо используется HTTP. Coder доверяет группе Authentik без подтверждения почты. Для внешнего доступа настройте TLS, обратные адреса входа и проверку личности.
- **Права.** Ограничьте сеть, тома и операции сервисов. В Cowork закройте Git, Docker и изменение проектных данных. В Development разрешите запись только в рабочую копию проекта.
- **Данные.** Сохраните защищённые копии `.site`, `.volumes` и именованных томов вместе с согласованным снимком баз данных. Клон репозитория создаёт чистый стенд.
