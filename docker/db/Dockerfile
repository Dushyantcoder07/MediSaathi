# SQLite has no server process. This tiny init container prepares the shared volume.
FROM alpine:3.20

RUN apk add --no-cache sqlite

CMD ["sh", "-c", "mkdir -p /data/uploads && sqlite3 /data/medisaathi.db 'PRAGMA journal_mode=WAL;' && echo 'SQLite volume ready' && exec tail -f /dev/null"]