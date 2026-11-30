# Graph Report - distributed_DB  (2026-11-30)

## Corpus Check
- 14 files · ~6,359 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 2, .example 1, .cfg 1)

## Summary
- 144 nodes · 180 edges · 11 communities (9 shown, 2 thin omitted)
- Extraction: 99% EXTRACTED · 1% INFERRED · 0% AMBIGUOUS · INFERRED: 1 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `d3f5f30d`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- services
- steps
- SQL readiness
- main.py
- dev.ps1
- test_boilerplate.py
- التقنيات ومتطلبات التحقق لمشروع Simple Banking
- haproxy
- Verify Simple Banking
- simple-banking

## God Nodes (most connected - your core abstractions)
1. `Start-Worktree()` - 11 edges
2. `التقنيات ومتطلبات التحقق لمشروع Simple Banking` - 8 edges
3. `Show-Doctor()` - 7 edges
4. `Invoke-Checks()` - 7 edges
5. `Verify Simple Banking` - 7 edges
6. `steps` - 6 edges
7. `serve()` - 6 edges
8. `services` - 6 edges
9. `Get-ApiProcess()` - 6 edges
10. `boilerplate` - 5 edges

## Surprising Connections (you probably didn't know these)
- None detected - all connections are within the same source files.

## Import Cycles
- None detected.

## Communities (11 total, 2 thin omitted)

### Community 0 - "services"
Cohesion: 0.08
Nodes (24): command, depends_on, entrypoint, image, command, image, volumes, command (+16 more)

### Community 1 - "steps"
Cohesion: 0.08
Nodes (24): defaults, runs-on, steps, timeout-minutes, run, jobs, boilerplate, name (+16 more)

### Community 2 - "SQL readiness"
Cohesion: 0.11
Nodes (16): Driving it with PowerShell, Gotchas, How to get to it (user POV), SQL readiness, Sub-features, Simple Banking verification map, Driving it with PowerShell, Gotchas (+8 more)

### Community 3 - "main.py"
Cohesion: 0.18
Nodes (5): database_ready(), main(), readiness(), serve(), wait_for_sql()

### Community 4 - "dev.ps1"
Cohesion: 0.34
Nodes (13): Get-ApiPort(), Get-ApiProcess(), Get-LocalEngine(), Get-ProxyPort(), Invoke-Checks(), Invoke-Compose(), Read-State(), Show-Doctor() (+5 more)

### Community 5 - "test_boilerplate.py"
Cohesion: 0.22
Nodes (5): live_api_url(), test_readiness_reports_unavailable_when_sql_is_unconfigured(), test_running_api_serves_overlapping_readiness_requests(), request(), test_running_swagger_and_openapi()

### Community 6 - "التقنيات ومتطلبات التحقق لمشروع Simple Banking"
Cohesion: 0.22
Nodes (8): إثبات التوزيع واستمرار الخدمة, اختيار الأدوات, التسليم, التقنيات ومتطلبات التحقق لمشروع Simple Banking, الفجوات بين القالب والديمو, تصميم البيانات المقترح, حالات الفشل ومعايير القبول, مسار الديمو وعقد الـAPI

### Community 7 - "haproxy"
Cohesion: 0.25
Nodes (8): depends_on, image, ports, volumes, host_ip, published, target, haproxy

### Community 8 - "Verify Simple Banking"
Cohesion: 0.29
Nodes (7): Cleanup, Doctor, Drive, Evidence, Helpers, Launch, Verify Simple Banking

## Knowledge Gaps
- **1 isolated node(s):** `simple-banking`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 80 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **2 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `services` connect `services` to `haproxy`?**
  _High betweenness centrality (0.041) - this node is a cross-community bridge._
- **What connects `simple-banking` to the rest of the system?**
  _1 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `services` be split into smaller, more focused modules?**
  _Cohesion score 0.08 - nodes in this community are weakly interconnected._
- **Why does `haproxy` connect `haproxy` to `services`?**
  _High betweenness centrality (0.019) - this node is a cross-community bridge._
- **Should `steps` be split into smaller, more focused modules?**
  _Cohesion score 0.08 - nodes in this community are weakly interconnected._
- **Should `SQL readiness` be split into smaller, more focused modules?**
  _Cohesion score 0.10952380952380952 - nodes in this community are weakly interconnected._