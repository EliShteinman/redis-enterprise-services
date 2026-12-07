# redis-enterprise-services

Creates Redis Enterprise databases with their users, as a saga: each operation fully succeeds, rolls back, or stops
for manual intervention. Today: single-site and Active-Active creation. Planned: edit, delete. What exists and what is
missing: `docs/overview.md`.

## Requirements

- Python 3.14 and [uv](https://docs.astral.sh/uv/).
- A Redis for the saga state, on one shard without sharding, with a user that has `+@all -@dangerous +info ~res:*`
  (`res:` is the key prefix, `RES_STATE__KEY_PREFIX`).
- The proxy that routes every cluster call by the `x-network` header to cluster-client; its URL is `cluster_client.url`, which
  has no default (`RES_CLUSTER_CLIENT__URL`).
- Redis Enterprise clusters listed in `helm/files/clusters.yaml`, as a tree of environment (`dev`, `prod`, `test`),
  network, site and cluster. A cluster is named by its FQDN. Each level may set the cluster admin user, the password of
  the database default user and overrides of the database defaults of `helm/files/defaults.yaml`.

## Installation

```bash
uv sync
uv run pre-commit install
```

`uv.lock` is not kept in git. `uv sync` creates it on the first run; the pre-commit hooks need it.

## Running

Locally, from the project root, with the virtual environment that `uv sync` created:

```bash
python run_local.py
curl localhost:8080/health
```

It passes `helm/files/` and reads the `RES_` variables from `.env` (below). Copy `helm/files/clusters.example.yaml` to
`helm/files/clusters.yaml` and fill it in; do not commit it.

Create a database (the request is in `docs/contracts/service-api.md`), then ask for its status by the returned
`trace_id`:

```bash
curl -X POST localhost:8080/v1/databases/create -u "$RES_AUTH__USERNAME:$RES_AUTH__PASSWORD" \
  -H 'content-type: application/json' \
  -H 'traceparent: 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01' -d @request.json
curl localhost:8080/v1/operations/4bf92f3577b34da6a3ce929d0e0e4736 -u "$RES_AUTH__USERNAME:$RES_AUTH__PASSWORD" \
  -H 'traceparent: 00-5c8a1e2f3b4d6e7f8091a2b3c4d5e6f7-1a2b3c4d5e6f7081-01'
```

Every command needs its own trace id: the same trace id again answers `202` again and starts nothing. The OpenAPI docs, with request examples, are at `/docs`.

## Configuration

Settings are in four files in `helm/files/`. The service reads them from the directory its caller passes; there is no
default. `run_local.py` passes `helm/files`.

| File | What | Changed when |
|---|---|---|
| `helm/files/clusters.yaml` | the clusters, as a tree of environment, network, site and cluster, with their admin users and the settings of each level | a cluster, site or network is added, or a value differs for one place |
| `helm/files/defaults.yaml` | what a database and its users get when nothing overrides it, and the service's own database name length limit | the defaults change |
| `helm/files/service.yaml` | how the service runs: the liveness path, server, logs, telemetry, the cluster client timeouts, saga state, retries, background work, liveness | the service is tuned |
| `helm/files/redis_api.yaml` | the waits on the Redis REST API and the default database tags | the waits or the tags are tuned |

The service reads the files from the folder named by `RES_CONFIG_DIR`. Each top-level key in a file is one settings
topic, and each topic loads itself: its own key from the files, then its own environment variables. No object holds the
whole config. An unknown key is refused when the service starts. Facts about Redis, the cluster client and the contract with the adapter (REST paths, field names, statuses, headers, name rules, the Redis rules a request is checked against, the error catalog, log formats) are not config: they live in `src/redis_enterprise_services/consts/`. Every value has
a default in its settings model, equal to what the files hold, and a value in a file overrides it. So without
`defaults.yaml`, `service.yaml` and `redis_api.yaml` the service starts with the same values. Only these have no
default and must be given: the clusters (`clusters.yaml`: environment, network, site, cluster FQDN, admin username and
password, and the default user password; `api_port` defaults to `9443`), the cluster client URL `cluster_client.url` (in no file: set
`RES_CLUSTER_CLIENT__URL`), the saga-state Redis below, and `telemetry.otlp_endpoint` when `telemetry.export_enabled` is true.
Any value can also be overridden by an environment variable with the `RES_` prefix and `__` between levels, for
example:

```bash
RES_LOG__LEVEL=DEBUG
```

The service needs five environment variables: `RES_CLUSTER_CLIENT__URL`, the URL of the proxy, the access to the Redis
that keeps the saga state, and the credentials its caller logs in with:

- `RES_STATE__URL`: its connection string, with its user and password (`redis://user:password@host:port` or
  `rediss://...`).
- `RES_STATE__KEY_PREFIX`: the prefix of every key the service writes there (for example `res:`), the one its Redis
  user is allowed to use.
- `RES_AUTH__USERNAME` and `RES_AUTH__PASSWORD`: the HTTP Basic credentials every `/v1/` request must carry. They are
  read only from the environment: an `auth` key in a config file stops the service at start.

Locally they can be kept in a `.env` file instead. It is read from the working directory, so run the service from the
project root: copy `.env.example` to `.env` there, fill it in and add `RES_CLUSTER_CLIENT__URL`. `.env` is never committed, holds only `RES_`
variables, and an environment variable with the same name wins over it.

Every other secret is in `helm/files/clusters.yaml`:

```yaml
clusters:
  prod:                                   # environment: dev, prod or test
    username: admin@example.com           # cluster admin user
    api_port: 9443
    default_user_password: <password>     # of the default user of every new database
    database:
      version: "8.4"
    networks:
      net-a:
        password: <password>              # the admin password of the clusters of this network
        sites:
          NY:
            clusters:
              cluster-a.net-a.example.com:
                type: generic
              orders.net-a.example.com:
                type: dedicated
                password: <password>      # this cluster has its own admin password
                database:
                  replication: false
```

- The key of a cluster is its FQDN, called at `https://<FQDN>:<api_port>`, or at the port written in the key
  (`cluster-a.net-a.example.com:9444`).
- `username`, `password`, `default_user_password`, `api_port` and `database` may be set on any level; the lowest level
  that sets a value wins. Every call to a cluster uses the admin user that the cluster ends up with.
- A cluster without `username`, `password`, `default_user_password` or a port, a repeated FQDN or API URL, or a value
  that cannot apply, stops the service at start with an error that names it.
- A request for `generic` gets the `type: generic` cluster of its site; a `dedicated` cluster only a request that names
  its FQDN.

Git holds only `helm/files/clusters.example.yaml`. Copy it to `helm/files/clusters.yaml` (or to a file per
environment, such as `prep-clusters.yaml`) and fill it in; files ending in `clusters.yaml` in `helm/files/` are ignored.

Traces and metrics are sent over OTLP when `telemetry.export_enabled` is true, to `telemetry.otlp_endpoint`: the
collector's base URL, with no trailing slash and no `/v1/...` path. The service adds `/v1/traces` and `/v1/metrics`.

Logs go to the console, as lines or JSON (`log.console_format`). With `log.file.enabled` they also go to a rotating
file (`log.file`, JSON by default). Requests to `/health` are left out of the logs below
`log.quiet_kept_level` (WARNING), and out of the traces and metrics.

## Tests, lint and type check

```bash
uv run pytest
```

`tests/integration/` runs the Redis scripts against the saga-state Redis given by the `RES_STATE__*` settings. Without
that Redis or those settings, the tests are skipped.

```bash
uv run ruff check . && uv run ruff format .
uv run basedpyright
uv run lint-imports
```

`lint-imports` checks the import direction between layers; the contracts are in `pyproject.toml`. The lint commands
run in pre-commit; the tests do not.
