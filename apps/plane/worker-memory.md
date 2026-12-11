# Plane worker memory comparison

Baseline captured on 11 December 2026 using `kubectl top pods -n plane --containers`.
The worker was running eight Celery child processes, with a 512 MiB request and
1 GiB limit. The chart starts Celery without specifying concurrency.

| Measurement | Before: concurrency 8 | After: concurrency 2 |
| --- | ---: | ---: |
| Worker | 688 MiB | Pending deployment |
| Total Plane containers | 1,563 MiB | Pending deployment |

These are point-in-time working-set measurements, not peak usage. After Argo CD
deploys the change, confirm the worker starts two children, collect the same
metrics after it settles, and check the RabbitMQ queue for backlog during normal
use and imports. Keep the existing memory request and limit until usage under
load is understood. The local chart is Plane CE 1.9.2 with only the worker
startup command changed; review that change when upgrading the chart.
