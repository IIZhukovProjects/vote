# Vote
Опросы без регистрации, QR и живые результаты. Создание `/`, голосование `/{id}`, проектор `/tv/{id}`.

## Проверки
Используйте toolchain из codegen.lock.yaml: `codegen validate`, `codegen generate --mode platform`, `python scripts/test.py`, `npm ci && npm run build` в apps/frontend. Интеграционные тесты используют отдельный чистый PostgreSQL по VOTE_TEST_DATABASE_URL, мигрируют его и проверяют независимые браузерные сессии, повторы и конкурентную запись. Не задавайте тестам адрес production.
Для локального запуска задайте VOTE_SIGNING_SECRET (случайные 32+ символа), VOTE_ORIGIN и ресурс PostgreSQL. Документация: docs/.
