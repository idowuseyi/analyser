#!/bin/sh

# Wait for Celery workers to be available
until celery -A core inspect ping --timeout=10; do
    >&2 echo "Waiting for Celery workers..."
    sleep 5
done

echo "Celery workers are available. Starting Flower..."
exec celery -A core flower --port=5555