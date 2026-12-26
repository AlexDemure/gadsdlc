# Настройка стенда

Запускайте установку от обычного пользователя с доступом к Docker. Для MCPHub каталог .site/mcphub должен быть доступен UID 1000. Для проверки использовался Linux и локальный Docker. Установка использует имя проекта Compose `gadsdlc`. Выберите свободный Docker-хост, если проект с таким именем уже существует.

## Первый вход

Портал слушает 127.0.0.1:59089. Authentik использует 59000, остальные интерфейсы — 59080–59086. Браузер должен направлять *.gad.localhost на 127.0.0.1. При проблемах с DNS добавьте в /etc/hosts строку

```text
127.0.0.1 authentik.gad.localhost gitlab.gad.localhost coder.gad.localhost happier.gad.localhost wiki.gad.localhost seafile.gad.localhost kaneo.gad.localhost hub.gad.localhost
```

Дождитесь конца установки. При ошибке посмотрите `./install.sh --status` и журнал нужного контейнера, например `docker logs --tail 50 gadsdlc-gitlab-1`. Исправьте причину и повторите установку. Не публикуйте необработанные логи. Проверка `--check` читает уже созданный .site/local.env.

## Управление командой

1. Добавьте запись в configuration/users.json. Задайте уникальные логин и адрес. Демо использует зарезервированный домен example.invalid.
2. Добавьте логин в configuration/access.json нужной фабрики. Список активных сотрудников создаёт общую группу. Фабрики создают отдельные группы и наборы инструкций. Права GitLab назначаются независимо от фабрик. В демонстрации каждый активный сотрудник получает Developer (30) в small-team. Для приёмки защищённой ветки назначьте уполномоченного Maintainer на своём сервере.
3. Для нового проекта добавьте группу в services/development/gitlab/configuration/access.json и путь вида group/project в configuration/projects.json. Удаление строки проекта не стирает данные GitLab.
4. Запустите `./install.sh`. Для увольнения сохраните запись сотрудника с `"active": false`, примените конфигурацию и отзовите действующие сессии, ключи MCP и токены сервисов. Простое исчезновение строки не блокирует ранее созданную учётную запись. Восстановление заблокированной учётной записи требует отдельной проверки.

## Рабочее место

Установщик готовит .site/profiles/LOGIN/cowork и .site/profiles/LOGIN/development-small-team. Каждый профиль содержит AGENTS.md и набор навыков. Для Development дополнительно доступны справочники и привязка проекта. Каталог пересобирается при установке. Сохраняйте персональные данные отдельно.

В Coder подключите собственный шаблон рабочего места. В окружении конкретного пользователя монтируйте только выбранный профиль в /home/node/.agents с правами чтения. Файл instructions.md используйте как AGENTS.md в /home/node/.codex и /home/node/.config/opencode. Дайте каждому режиму отдельный /workspace/personal. При смене профиля пересоздайте привязки томов. Настройте свой провайдер и MCP в пределах разрешений сотрудника. Секреты и сеансы не должны попадать в профиль.

Для Kaneo создайте доску и заполните workspaceId и projectId в [привязке проекта](../factories/small/team/development/configuration/connections/project.json). Укажите библиотеку Seafile, раздел Wiki.js и адрес DEV после их создания. До этого практикуйтесь на docs/story.md в локальном GitLab. В наборе нет исходного кода приложения Fieldnotes.

## Дополнительные компоненты

- ExcaliSelf поставляется как отдельный [Compose](../services/tools/excaliself/compose.yaml). Укажите DRAW_POSTGRES_PASSWORD, DRAW_BETTER_AUTH_SECRET и собственные параметры OIDC.
- [Материалы](../integrations/assets/route.yaml) публикуются из отдельного репозитория assets с веткой main. Понадобятся идентификатор проекта, доступ на чтение GitLab и токен целевой библиотеки Seafile. Маршрут сверяет байты файла после загрузки. Удаления требуют отдельной сверки.
- [Релизы](../integrations/releases/route.yaml) читаются раз в минуту. Задайте RELEASE_SOURCE (URL API списка релизов проекта), RELEASE_PROJECT, RELEASE_SINCE (Unix time), APPRISE_ENDPOINT и APPRISE_TAG. GITLAB_READER храните в отдельном закрытом файле. Перед запуском подключите сеть адресата и постоянный каталог /state с правом записи. Попытка фиксируется до отправки. При ошибке сначала проверьте фактическую доставку. Повтор с тем же тегом автоматически подавляется.
- Для внешних маршрутов используйте соответствующий compose.yaml с корнем репозитория в качестве project directory, контрольной суммой route.yaml в ROUTE_SHA и собственными файлами окружения вне Git. Эти маршруты рассчитаны на отдельную инфраструктуру. В локальной сети демо внешняя рассылка отключена.

## Перед работой с реальными данными

Демо использует HTTP на loopback и доверяет закрытой группе Authentik без подтверждения адреса в Coder. Не публикуйте эти порты в интернет. Для сети команды подготовьте TLS, адреса и callback URL, откажитесь от локальных послаблений OIDC и проверьте права каждого сервиса. В MCPHub используется отдельное административное подключение.

Для Cowork исключите доступ к Git, Docker, записи на доски и сетевым операциям изменения проекта. Выдавайте опубликованные материалы только для чтения. [Фрагмент AppArmor](../infrastructure/security/cowork.apparmor) требует отдельного профиля и сетевой политики. Для Development ограничьте рабочий каталог, MCP и CI конкретным проектом. Привилегированное администрирование держите вне обоих режимов.

Сохраняйте защищённую резервную копию .site, .volumes и именованных томов Docker с согласованным снимком баз. Проверьте восстановление на отдельном хосте. Клон репозитория создаёт чистый стенд без рабочих данных и секретов.

## Схемы

Исходники находятся в [architecture](architecture/), готовые PNG — в корне репозитория. Для интерактивного просмотра используйте Archify 3.4.0 с установленным Node.js. Задайте ARCHIFY как абсолютный путь к bin/archify.mjs.

```bash
node "$ARCHIFY" render architecture docs/architecture/team.json /tmp/team.html
node "$ARCHIFY" render architecture docs/architecture/cloud.json /tmp/cloud.html
node "$ARCHIFY" render sequence docs/architecture/delivery.json /tmp/delivery.html
```

## Где что менять

| Задача | Путь |
| --- | --- |
| Добавить сотрудника или поставить active в false | [configuration/users.json](../configuration/users.json) |
| Изменить проекты | [configuration/projects.json](../configuration/projects.json) |
| Назначить режим | [Cowork](../factories/cowork/configuration/access.json) или [Development](../factories/small/team/development/configuration/access.json) |
| Настроить карточки портала | [webserver/configuration/links.json](../webserver/configuration/links.json) |
| Изменить конкретный сервис | [services/](../services/) |
| Настроить доставку материалов и релизов | [integrations/](../integrations/) |
| Отредактировать схемы | [Исходники для Archify](architecture/) |

Для применения настроек повторите `./install.sh`. Проверка собранной конфигурации — `./install.sh --check`. Остановка с сохранением данных — `./install.sh --stop`.
