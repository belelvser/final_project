# DVC и Google Drive

Полная витрина хранится как `data/features.parquet`. DVC отслеживает её версию
в `data/features.parquet.dvc`. Remote `gdrive` указывает на
[папку проекта](https://drive.google.com/drive/folders/1UWKlJYeLwr_wVdCN2rZj8sk1wQqIL3Ou).

## Установка и восстановление данных

Из корня репозитория, в PowerShell:

```powershell
py -3.13 -m venv .venv-dvc
.\.venv-dvc\Scripts\python.exe -m pip install -r requirements-dvc.txt
```

`dvc init` повторять после клонирования не нужно. Для доступа к remote
пользователю Google необходимо разрешение на папку. Настройте собственный
OAuth-клиент по шагам ниже, затем выполните `dvc pull` вместо `dvc push`.
Общий доступ «по ссылке» не гарантирует доступ DVC. Владелец папки должен
предоставить доступ конкретному Google-аккаунту. Demo доступен без этой настройки.

## Если Google блокирует общее приложение DVC

Для проекта нужен собственный OAuth-клиент. Эта процедура описана в
[официальной документации DVC](https://dvc.org/doc/user-guide/data-management/remote-storage/google-drive).

1. Откройте [Google Cloud Console](https://console.cloud.google.com/), создайте
   отдельный проект, например `bda-final-dvc`, либо выберите свой существующий.
2. В **APIs & Services → Library** включите **Google Drive API**.
3. В **Google Auth Platform** настройте название приложения и контактный адрес.
   Для личного аккаунта выберите аудиторию **External** и режим **Testing**.
4. В **Audience → Test users** добавьте Google-аккаунт, которому принадлежит
   папка данных. Если приложение требует scope, добавьте Google Drive API:
   `https://www.googleapis.com/auth/drive`.
5. В **Clients → Create client** выберите **Desktop app**, создайте клиент
   и скачайте JSON. Сохраните его локально, например в
   `final_project/secrets/oauth-client.json`.
6. Выполните:

```powershell
.\.venv-dvc\Scripts\python.exe scripts/configure_gdrive.py secrets/oauth-client.json
.\.venv-dvc\Scripts\dvc.exe push
```

7. Авторизуйте свой тестовый аккаунт в открывшемся браузере. После загрузки
   проверьте совпадение локальной и удалённой версии:

```powershell
.\.venv-dvc\Scripts\dvc.exe status -c
```

Клиент сохраняется только в `.dvc/config.local`, а токен пользователя DVC хранит
в локальном кэше. `secrets/` и `.dvc/config.local` исключены из Git.

## Новая версия витрины

После намеренного обновления данных нужно обновить SHA256 в `config.json`
и `data/provenance.json`, проверить схему и происхождение новой витрины, затем:

```powershell
.\.venv-dvc\Scripts\dvc.exe add data/features.parquet
.\.venv-dvc\Scripts\dvc.exe push
git add data/features.parquet.dvc data/.gitignore config.json data/provenance.json
git commit -m "Update versioned feature dataset"
```

В Git сохраняется указатель версии, а содержимое витрины передаётся через DVC.
SHA256 конвейера проверяет байты входа дополнительно к контрольной сумме DVC.

## Проверка публикации

04.12.2026: выполнены `dvc init`, настройка remote, `dvc add` и `dvc push`.
После блокировки общего клиента автор настроил собственный OAuth-клиент.
В отдельном каталоге с пустым DVC-кэшем выполнен `dvc pull`:
`1 file fetched and 1 file added`.
SHA256 восстановленного файла:
`f9ddec993c4f50798723c4fbf4cbeb4826ee9cc909639e3c045ee937f644842e`.
