# Необязательная интеграция Fieldnotes с Kestra

Используйте с отдельным экземпляром Kestra и настроенным исполнителем. Базовая установка Fieldnotes не включает их автоматически. Пример не содержит ключей, рабочих карточек и подключений.

## Сборка

Из корня репозитория выполняются следующие команды с Python 3.12, PyYAML и Node.js.

```sh
python3 installation/modes/build.py
python3 services/workspace/kestra/production/flows.py \
  .site/modes/fieldnotes-development/kestra/factory.development.fieldnotes \
  services/workspace/kestra/production/generated
node --test services/workspace/kestra/production/server.test.cjs
python3 -B -m unittest discover -s services/workspace/deputy
```

Импортируйте сгенерированные history, task и revision в тестовое пространство Kestra. Поручение revision обрабатывает замечания без изменения схемы истории. В закрытой сети имя development должно вести на исполнителя по порту 8092. Не публикуйте порт в интернете.

## Исполнитель

Запускайте production/server.cjs под непривилегированной учётной записью из /opt/runner/production, рядом с /opt/runner/worker/models.cjs. Установите HOST на внутренний IP, ORCHESTRATOR на адрес источника запросов Kestra. Нужны timeout, CLI Codex или OpenCode и доступ к модели. В отдельном изолированном контейнере подключите /profiles/config.toml и каталог модели либо /profiles/opencode.json только для чтения. Исключите доступ к личным каталогам и сокету Docker.

Подключите /inbox только для чтения и /results для записи. Оператор кладёт в /inbox задание JSON с полями case, flow, materials и steps. Имя файла состоит из SHA-256 исходных байтов и .json. Передайте этот хеш в ticket. Порядок id в steps соответствует последним сегментам URI графа. Этап agent получает agent и prompt. Для decision нужен файл /inbox/<ticket>/<step>.json с полями ticket, step, author, accepted, evidence и parent с SHA-256 предыдущего результата. Право создавать эти файлы оставьте оператору. Простой ответ модели не подтверждает поставку.

## Заместитель

[Отдельный клиент](../deputy/README.md) предназначен для установки, в которой подключён профиль MCPHub с инструментами Kaneo. Адаптер читает назначение и статус, для возврата использует процесс revision. Для проверки логики переходов без подключения к внешним системам используйте тесты из раздела сборки.
