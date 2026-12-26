# GAD SDLC

[![AI Software Factory](https://img.shields.io/badge/AI-Software_Factory-8250DF)](docs/architecture/)
[![Self-hosted](https://img.shields.io/badge/Self--hosted-Docker_Compose-0969DA)](docker-compose.yaml)
[![Open source](https://img.shields.io/badge/Open_source-MIT-1A7F37)](LICENSE)

**GAD SDLC — AI-фабрика разработки для небольших команд на собственном сервере.** Агенты работают с требованиями, кодом и ревью. Команда задаёт процесс без программирования и решает, когда принять изменения.

Начните задачу на телефоне в **Happier**. За компьютером откройте ту же папку в **Orca, VS Code или Cursor** через SSH. Проект остаётся на сервере. Из удалённого терминала можно вернуться в активный разговор или продолжить задачу с другим агентом по сохранённому контексту.

[Быстрый старт](#быстрый-старт) · [Подключение клиентов](docs/clients.md) · [Схемы архитектуры](docs/architecture/) · [Настройка команды](docs/setup.md)

## Быстрый старт

Для локального демо нужны Linux x86-64, Docker с Compose v2.24.4+ или v5, Git, Bash, curl, jq, openssl и flock.

```bash
git clone https://github.com/AlexDemure/gadsdlc.git
cd gadsdlc
./install.sh
```

1. Откройте [Workspace](http://localhost:59089) на этом компьютере и выберите **GitLab → authentik**.
2. Войдите как `manager`. Пароль для первого входа покажет `cat .site/passwords/manager`.
3. Откройте [учебную задачу в GitLab](http://gitlab.gad.localhost:59080/small-team/fieldnotes/-/blob/main/docs/story.md). Затем войдите в Coder через **OpenID Connect** с той же учётной записью.

Установщик создаёт четыре учётные записи, приватный проект и профили агентов. Для работы с ИИ [подключите рабочую среду, модель и MCP](docs/setup.md#рабочее-место). Остановить демо с сохранением данных можно командой `./install.sh --stop`.

<details>
<summary>Посмотреть портал Workspace</summary>

![Портал локального стенда с подключениями к сервисам](workspace.png)

</details>

## Как работает команда

**[Cowork](factories/cowork/)** — личная работа с документами, отчётами и медиа. Материалы остаются в персональной папке. Для этого режима выдайте агенту доступ к проектам только на чтение.

**[Development](factories/small/team/development/)** — работа над проектом. Агент уточняет требования и передаёт согласованный план разработчику. Ревью можно повторять после каждого исправления. Для слияния проверенного MR нужна отдельная команда человека. [Пройти сценарий от задачи до релиза →](docs/walkthrough.md)

**No-code настройка.** Codex CLI и OpenCode используют общие [навыки](factories/small/team/development/skills/) и [шаблоны](factories/small/team/development/templates/). Меняйте их в Markdown, назначайте участников в JSON. Например, чтобы унифицировать документацию, отредактируйте [шаблон Wiki.js](factories/small/team/development/templates/wiki-page.md).

## Участие в проекте

[Сообщите о проблеме](https://github.com/AlexDemure/gadsdlc/issues) или предложите изменение через pull request. Укажите, что изменилось и как это проверить на локальном стенде. Удалите из примеров токены, личные данные и внутренние адреса.

## Лицензия

[MIT](LICENSE) © AlexDemure. Подключаемые сервисы и модели распространяются на условиях их авторов.
