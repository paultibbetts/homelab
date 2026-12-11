# Plane worker memory comparison

Baseline captured on 11 December 2026 using `kubectl top pods -n plane --containers`.
The worker was running eight Celery child processes, with a 512 MiB request and
1 GiB limit. The chart starts Celery without specifying concurrency.

| Measurement | Before: concurrency 8 | After: concurrency 2 |
| --- | ---: | ---: |
| Worker | 688 MiB | 267 MiB |
| Total Plane containers | 1,563 MiB | 1,078 MiB |

The after snapshot was captured on 11 December 2026, after deployment. The worker
had two child processes and the Celery queue had one consumer, zero ready jobs,
and zero unacknowledged jobs. These are point-in-time working-set measurements,
not peak usage. Continue checking queue backlog during normal use and imports.
Keep the existing memory request and limit until usage under
load is understood. The local chart is Plane CE 1.9.2 with only the worker
startup command changed; review that change when upgrading the chart.
