# redis-enterprise-services

Creates and deletes Redis Enterprise databases with their users and updates their permissions, as a saga: each
operation fully succeeds, rolls back, or stops for manual intervention. Today: single-site and Active-Active creation,
delete and permissions update. Planned: settings edit. What exists and what is missing: `docs/overview.md`.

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

In a container, from the project root:

```bash
docker build -f docker/Dockerfile -t redis-enterprise-services .
docker run -p 8080:8080 -e RES_CLUSTER_CLIENT__URL -e RES_STATE__URL -e RES_STATE__KEY_PREFIX \
  -e RES_AUTH__USERNAME -e RES_AUTH__PASSWORD \
  -e RES_CONFIG_DIR=/etc/redis-enterprise-services \
  -v "$PWD/helm/files:/etc/redis-enterprise-services:ro" redis-enterprise-services
```

The image runs `docker/entrypoint.py` as user `10001` in group `0`. No configuration file is built into it: it reads
the four files from the directory in `RES_CONFIG_DIR`, so mount them there. `RES_CONFIG_DIR` has no default; without it
the container stops at once with an error that names it. The `RES_CLUSTER_CLIENT__URL` and `RES_STATE__*` variables are taken here from the
shell. With `RES_LOG__FILE__ENABLED=true` the service also writes a JSON log to `/app/logs/app.log`, the only
directory in the image it can write to.

## Configuration

Settings are in four files in `helm/files/`. The service reads them from the directory in `RES_CONFIG_DIR`; there is
no default. `run_local.py` sets it to `helm/files` when it is not set, and the Helm chart sets it to the directory it
mounts the files into (`mounts.config`).

| File | What | Changed when |
|---|---|---|
| `helm/files/clusters.yaml` | the clusters, as a tree of environment, network, site and cluster, with their admin users and the settings of each level | a cluster, site or network is added, or a value differs for one place |
| `helm/files/defaults.yaml` | what a database and its users get when nothing overrides it, the service's own database name length limit, and the largest values a request may ask for | the defaults change |
| `helm/files/service.yaml` | how the service runs: the liveness path, server, logs, telemetry, the cluster client timeouts, saga state, retries, background work, liveness | the service is tuned |
| `helm/files/redis_api.yaml` | the waits on the Redis REST API, how long a CRDB task result is kept, and the default database tags | the waits, the task result time or the tags are tuned |

Each top-level key in a file is one settings topic, and each topic loads itself: its own key from the files, then its own environment variables. No object holds the
whole config. An unknown key is refused when the service starts. Facts about Redis, the cluster client and the contract with the adapter (REST paths, field names, statuses, headers, name rules, the Redis rules a request is checked against, the error catalog, log formats) are not config: they live in `src/redis_enterprise_services/consts/`. Every value has
a default in its settings model, equal to what the files hold, and a value in a file overrides it. So without
`defaults.yaml`, `service.yaml` and `redis_api.yaml` the service starts with the same values. Only these have no
default and must be given: the clusters (`clusters.yaml`: environment, network, site, cluster FQDN, admin username and
password, and the default user password; `api_port` defaults to `9443`), the cluster client URL `cluster_client.url` (in no file: set
`RES_CLUSTER_CLIENT__URL`; the Helm chart sets it), the saga-state Redis below, and `telemetry.otlp_endpoint` when `telemetry.export_enabled` is true.
Any value can also be overridden by an environment variable with the `RES_` prefix and `__` between levels, for
example:

```bash
RES_LOG__LEVEL=DEBUG
```

`RES_API__PUBLIC_URL` (`api.public_url`; `publicUrl` in the Helm chart) is optional: the URL callers reach the service at, without a slash at the end,
for example `https://gateway.example/redis`. It starts the `Location` header of every accepted command. Without it the
header holds only the path, `/v1/operations/{trace_id}`.

The service needs five environment variables: `RES_CLUSTER_CLIENT__URL`, the URL of the proxy, the access to the Redis
that keeps the saga state, and the credentials its caller logs in with:

- `RES_STATE__URL`: its connection string, with its user and password (`redis://user:password@host:port` or
  `rediss://...`).
- `RES_STATE__KEY_PREFIX`: the prefix of every key the service writes there (for example `res:`), the one its Redis
  user is allowed to use.
- `RES_AUTH__USERNAME` and `RES_AUTH__PASSWORD`: the HTTP Basic credentials every request must carry, except to `/health`, `/openapi.json` and `/docs`. Printable ASCII only, and no `:` in the username. They are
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
The metrics, their attributes and what to alert on are in `docs/design/metrics.md`.

Logs go to the console, as lines or JSON (`log.console_format`). With `log.file.enabled` they also go to a rotating
file (`log.file`, JSON by default). Requests to `/health` are left out of the logs below
`log.quiet_kept_level` (WARNING), and out of the traces and metrics.

## Deployment (Helm)

The chart is in `helm/`. The service is installed once per environment and reaches every cluster through the proxy.

- `helm/values.yaml` is the structure of the chart. The values that differ per environment are empty there and
  required: an install without one of them fails and names it.
- `helm/my-values.yaml` is a filled example of one environment (PREP), with a comment on every field. Copy it per
  environment and fill it in.

```bash
helm upgrade --install redis-enterprise-services helm -f helm/my-values.yaml -f <secrets>.yaml
```

What to fill:

| Value | What |
|---|---|
| `image.registry` | the registry host the images are pulled from, with its repository path when there is one; the image is `<image.registry>/<image.repository>:<image.tag>` |
| `image.tag` | the image tag; empty means the `appVersion` of `Chart.yaml` |
| `imagePullSecrets` | the pull secrets of the namespace that open the registry (`- name: <secret>`); `[]` when none is needed |
| `route.host` | the full host name the adapter calls the service at |
| `route.tls.certificate`, `route.tls.key`, `route.tls.caCertificate` | optional: the Route's own certificate (PEM), its private key and its CA chain; without them the router's default certificate is used. `certificate` and `key` come together. Keep the key out of git, like the secrets |
| `publicUrl` | optional: the URL the adapter reaches the service at, without a slash at the end; the service gets it as `RES_API__PUBLIC_URL` and starts the `Location` header with it. Empty: the header holds only the path |
| `clusterClient.url` | the URL of the proxy; the service gets it as `RES_CLUSTER_CLIENT__URL` |
| `files` | for each of the four files the service reads, the name of the file in `helm/files/` that is mounted under it |
| `secret.RES_STATE__URL`, `secret.RES_STATE__KEY_PREFIX` | the access to the Redis that keeps the saga state |
| `secret.RES_AUTH__USERNAME`, `secret.RES_AUTH__PASSWORD` | the HTTP Basic credentials the adapter sends on every request |
| `secret.ELASTIC_PASSWORD` | the password of the collector's Elasticsearch user, required when `collector.enabled` is true |
| `collector.enabled`, `collector.elasticsearch` | the sidecar and the Elasticsearch it sends to (endpoint, username) |
| `config` | non-secret `RES_*` overrides for the environment |

- Every key of `secret` goes into the Secret of the release. Keep the real values out of git: in a second values file
  that is not committed, as above, or with `--set-string`.
- The routing header names (`x-network` and the others) are fixed in `src/redis_enterprise_services/consts/cluster_client.py`; they are not values.
- The four files are mounted into one directory, `mounts.config` (`/etc/redis-enterprise-services`), and the chart
  sets `RES_CONFIG_DIR` to it. `defaults.yaml`, `service.yaml` and `redis_api.yaml` come from a ConfigMap. The file
  mapped to `clusters.yaml` holds the cluster passwords, so it comes from a Secret (`<release>-clusters`).

To add the files of an environment, put them in `helm/files/` under their own names and map them in the values file
of that environment:

```yaml
files:
  clusters.yaml: prod-clusters.yaml
  defaults.yaml: defaults.yaml
  service.yaml: service.yaml
  redis_api.yaml: redis_api.yaml
```

`helm/files/clusters.example.yaml` is the explained example with placeholders; a filled clusters file holds passwords and
is never committed. A name that is not a file in `helm/files/` fails the install. Adding a cluster is an edit of the
environment's clusters file and a `helm upgrade`, with no new image.

- `terminationGracePeriodSeconds` (600) is a ceiling, the most a rollout waits. On stop the service waits only for the
  operations that are running and exits as soon as they finish, at once when none is. An operation still running after
  600 seconds is cut off.
- `collector.enabled: true` adds an OpenTelemetry Collector sidecar that sends the JSON log file, the traces and the
  metrics to Elasticsearch, and turns on the log file and the telemetry export of the service. It runs as a native
  sidecar (an init container with `restartPolicy: Always`, Kubernetes 1.29 or later), so it stops after the service and
  keeps sending the logs while the service waits for its operations. It writes to the data streams
  `{logs,traces,metrics}-redis_enterprise_services.otel-default`, which the Elastic user needs to write to, and keeps
  its read position in the log file on a volume limited to `collector.stateSizeLimit` (64Mi).
- The liveness and readiness probes call `api.liveness_path` of the mounted `service.yaml` (today `/health`), so the chart and the service read the path from the same file.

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
