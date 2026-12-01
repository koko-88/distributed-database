# Graph Report - distributed_DB  (2026-11-30)

## Corpus Check
- 20 files · ~9,606 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 7 file(s) not represented in the graph (top: (none) 3, .example 1, .log 1)

## Summary
- 239 nodes · 358 edges · 15 communities (12 shown, 3 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 7 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `afe6cc1a`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- services
- steps
- SQL readiness
- main.py
- dev.ps1
- test_banking.py
- التقنيات ومتطلبات التحقق لمشروع Simple Banking
- haproxy
- Verify Simple Banking
- simple-banking
- banking.py
- project.yml
- test_boilerplate.py

## God Nodes (most connected - your core abstractions)
1. `_run()` - 11 edges
2. `Start-Worktree()` - 11 edges
3. `_write()` - 10 edges
4. `create_transfer()` - 10 edges
5. `Result` - 9 edges
6. `transfer()` - 8 edges
7. `create_account()` - 8 edges
8. `التقنيات ومتطلبات التحقق لمشروع Simple Banking` - 8 edges
9. `connect()` - 7 edges
10. `get_account()` - 7 edges

## Surprising Connections (you probably didn't know these)
- `test_live_transfer_and_replay()` --calls--> `connect()`  [EXTRACTED]
  tests/test_banking.py → app/banking.py
- `test_live_transfer_load_uses_all_gateways()` --calls--> `connect()`  [EXTRACTED]
  tests/test_banking.py → app/banking.py
- `test_live_serialization_retry()` --calls--> `transfer()`  [EXTRACTED]
  tests/test_banking.py → app/banking.py
- `create_account()` --references--> `post()`  [EXTRACTED]
  app/main.py → tests/test_banking.py
- `create_transfer()` --references--> `post()`  [EXTRACTED]
  app/main.py → tests/test_banking.py

## Import Cycles
- None detected.

## Communities (15 total, 3 thin omitted)

### Community 0 - "services"
Cohesion: 0.08
Nodes (24): command, depends_on, entrypoint, image, command, image, volumes, command (+16 more)

### Community 1 - "steps"
Cohesion: 0.08
Nodes (23): defaults, runs-on, steps, timeout-minutes, run, jobs, boilerplate, name (+15 more)

### Community 2 - "SQL readiness"
Cohesion: 0.07
Nodes (26): Accounts and transfers, Driving it with pytest and HTTP, Gotchas, How to get to it (user POV), Sub-features, Driving it with pytest and Docker Compose, Gotchas, How to get to it (user POV) (+18 more)

### Community 3 - "main.py"
Cohesion: 0.10
Nodes (14): AccountInput, AccountView, bank_response(), create_account(), create_transfer(), database_ready(), get_account(), initialize_schema() (+6 more)

### Community 4 - "dev.ps1"
Cohesion: 0.33
Nodes (13): Get-ApiPort(), Get-ApiProcess(), Get-LocalEngine(), Get-ProxyPort(), Invoke-Checks(), Invoke-Compose(), Read-State(), Show-Doctor() (+5 more)

### Community 5 - "test_banking.py"
Cohesion: 0.24
Nodes (10): assert_balance(), live_bank(), open_account(), post(), test_live_serialization_retry(), test_live_transfer_and_replay(), test_live_transfer_load_uses_all_gateways(), send_transfer() (+2 more)

### Community 6 - "التقنيات ومتطلبات التحقق لمشروع Simple Banking"
Cohesion: 0.25
Nodes (8): إثبات التوزيع واستمرار الخدمة, اختيار الأدوات, التسليم, التقنيات ومتطلبات التحقق لمشروع Simple Banking, الفجوات بين القالب والديمو, تصميم بيانات الباك إند, حالات الفشل ومعايير القبول, مسار الديمو وعقد الـAPI

### Community 7 - "haproxy"
Cohesion: 0.25
Nodes (8): depends_on, image, ports, volumes, host_ip, published, target, haproxy

### Community 8 - "Verify Simple Banking"
Cohesion: 0.29
Nodes (7): Cleanup, Doctor, Drive, Evidence, Helpers, Launch, Verify Simple Banking

### Community 11 - "banking.py"
Cohesion: 0.20
Nodes (13): connect(), create_account(), apply(), _error(), get_account(), perform(), Result, _run() (+5 more)

### Community 12 - "project.yml"
Cohesion: 0.08
Nodes (25): activation_command, activation_command_timeout, added_modes, agent_interface, default_modes, encoding, excluded_apis, excluded_tools (+17 more)

### Community 13 - "test_boilerplate.py"
Cohesion: 0.22
Nodes (5): live_api_url(), test_readiness_reports_unavailable_when_sql_is_unconfigured(), test_running_api_serves_overlapping_readiness_requests(), request(), test_running_swagger_and_openapi()

## Knowledge Gaps
- **1 isolated node(s):** `simple-banking`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 122 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **3 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `create_transfer()` connect `main.py` to `banking.py`, `test_banking.py`?**
  _High betweenness centrality (0.015) - this node is a cross-community bridge._
- **What connects `simple-banking` to the rest of the system?**
  _1 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `services` be split into smaller, more focused modules?**
  _Cohesion score 0.08 - nodes in this community are weakly interconnected._
- **Why does `services` connect `services` to `haproxy`?**
  _High betweenness centrality (0.015) - this node is a cross-community bridge._
- **Should `steps` be split into smaller, more focused modules?**
  _Cohesion score 0.08333333333333333 - nodes in this community are weakly interconnected._
- **Why does `التقنيات ومتطلبات التحقق لمشروع Simple Banking` connect `التقنيات ومتطلبات التحقق لمشروع Simple Banking` to `SQL readiness`?**
  _High betweenness centrality (0.011) - this node is a cross-community bridge._
- **Should `SQL readiness` be split into smaller, more focused modules?**
  _Cohesion score 0.06951871657754011 - nodes in this community are weakly interconnected._