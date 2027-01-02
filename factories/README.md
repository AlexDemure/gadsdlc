# Фабрики Workspace

[Личная работа](cowork/factory.yaml) и [разработка проекта](development/fieldnotes/factory.yaml) имеют одинаковую основу. Рабочее место сохраняет имя `cowork` или `fieldnotes-development`. Сотрудник выбирает его в Coder. У нового проекта путь `development/<проект>/`, имя агента `<проект>-development`.

| Что изменить | Файл внутри режима |
| --- | --- |
| Название, точка входа, результаты | `factory.yaml` |
| Состав команды и назначенные навыки | `access/team.yaml` |
| Ответственность и тип исполнителя | `access/roles/<роль>/role.yaml` |
| Навык роли | `access/roles/<роль>/skills/<команда>.yaml` |
| Инструкции при входе | `workflow/instructions/NN-<раздел>.yaml` |
| Окружение и доступные инструменты | `integrations/runtime/profile.yaml`, `integrations/tools/mcphub.yaml` |

## Проект

Начните с [маршрутов](development/fieldnotes/workflow/routes.yaml). Например, `development.backend` указывает на каталог [этапа](development/fieldnotes/workflow/development/backend/). В `plan.yaml` задают вход и порядок работы, в `todo.yaml` проверки, в `artifacts.yaml` ожидаемый результат. Навык ссылается на тот же этап через `stage`. Для новой задачи редактируют её собственный план и материалы в рабочем месте. Регламент меняют только при изменении процесса.

Общие команды и состояния задачи находятся в `workflow/coordination/`. Правила продолжения, решений и отчётности лежат в `workflow/rules/`. Двузначный номер в именах инструкций и правил задаёт порядок чтения. Порядок этапов истории задаёт список в маршруте.

В `integrations/` размещены настройки досок `tracking/kaneo/`, правила `source/gitlab/` и уведомления `notifications/telegram/`. Значения секретов в репозиторий не добавляйте.

## Проверка и сборка

Выполните из корня репозитория.

```sh
python3 -B -m unittest discover -s installation/modes
python3 -B installation/modes/build.py
```

Сборка проверяет имена, назначения, навыки и ссылки на этапы до замены `.site/modes`. Отдельное дерево создаётся для каждого активного режима.

- `configuration/` используют установщик и персональные профили.
- `open-factory/` содержит манифест [Open Factory Spec 0.2.0](https://github.com/warpdotdev/open-factory-spec/blob/131a6e04ef01c287967a0470a55a9cf48b05b907/SPEC.md), `workers/<роль>/worker.md` и навыки этой роли. Каждый режим имеет одну роль `foreman`. Тип роли не выдаёт права сотруднику. В этом профиле спецификации репозитории и среду назначает Workspace. Параметры режима находятся в расширении `x-workspace`.
- `kestra/factory.development.fieldnotes/` содержит [файлы пространства имён Kestra](https://kestra.io/docs/concepts/namespace-files). Для проекта сборщик выдаёт порядок этапов в `routes/`, их содержимое в `stages/` и регламент задачи в `process.yaml`. Эти файлы служат входом для процессов. Сборка не меняет сервер Kestra и не запускает процессы.

Храните в Git только исходные YAML. Сборщик отклоняет старые одиночные манифесты, неизвестные YAML, повторные ключи, ссылки на файлы и псевдонимы YAML.
