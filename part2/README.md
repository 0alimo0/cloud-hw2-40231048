# Lab queue

The service uses Python 3.12 and stores the waiting names in FIFO order.

## Test on Linux

From `part2/`:

```sh
python -m pip install -r requirements-dev.txt
pytest
```

On Windows, run those commands in a Linux Docker container or WSL.

## Single container

From `part2/`, copy `.env.example` to `.env` and set `APP_PORT` if needed.

```sh
docker compose -p hw2-single -f compose.single.yaml up -d --build
docker compose -p hw2-single -f compose.single.yaml ps
```

Import `postman/lab-queue.postman_collection.json` in Postman. Set `baseUrl`
to the published port and send `GET /health`, `POST /join` with
`{"name":"Ali"}`, and `POST /next` in that order. The `queue-data` volume
persists when the app container is recreated. Use `down` without `-v` to stop
the stack while keeping the queue.

## Three replicas

Stop the single-container stack first if it uses the same port.

```sh
docker compose -p hw2-file up -d --build --scale app=3
docker compose -p hw2-file ps
docker compose -p hw2-file logs proxy
python tools/concurrent_join.py --url http://127.0.0.1:8000 --drain
```

Use a fresh project or a confirmed empty test queue for concurrency checks.
The `--drain` option consumes the queue. Nginx sends requests to the replicas
it discovers via Docker DNS and logs the upstream addresses.

The final implementation uses an exclusive Linux `flock` on a separate
`queue.lock` file for both operations. The lock covers reading, writing and
computing the ticket. A temporary file in the same directory is atomically
renamed over `queue.txt` while the lock is held.

For the simultaneous removal check, first fill an empty queue with
`concurrent_join.py` without `--drain`, then run:

```sh
python tools/concurrent_next.py --url http://127.0.0.1:8000
```

## Redis and Prometheus

Run the optional stack with a separate project and set `APP_PORT` to an
unused port in `.env`. The app uses the internal Redis service at
`redis://db:6379/0`; the host does not need a published Redis port.

```sh
docker compose -p hw2-redis -f compose.redis.yaml --profile metrics up -d --build --scale app=3
docker compose -p hw2-redis -f compose.redis.yaml --profile metrics ps
```

Omit `--profile metrics` to run Redis without Prometheus. With the profile
enabled, open `http://127.0.0.1:9090/targets` (or use `PROM_PORT`). The
three app targets are discovered separately. Use `max(queue_length)` for the
shared queue and sum rates across replicas for request counts and latencies.
The exporter reports Redis availability independently of the scrape status.

Redis appends writes to an AOF on `redis-data` and syncs about every second.
Recreate only the DB container to check persistence, retaining its volume.
After a sudden failure, recent unsynced operations may be lost.
