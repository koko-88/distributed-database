[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('doctor', 'setup', 'up', 'check', 'down', 'idempotent-sends',
        'try-multiple-insertions-at-the-same-time', 'retry-on-failed-serialization',
        'connection-failover', 'take-down-a-node')]
    [string]$Action = 'doctor',
    [switch]$Json,
    [switch]$Demo,
    [ValidateRange(1, 3600)]
    [int]$SqlTimeoutSeconds = 1200,
    [string]$PythonPath
)

$minimumPowerShell = [version]'7.2'

function Update-SetupPath {
    $paths = @($env:Path) + @(
        [Environment]::GetEnvironmentVariable('Path', 'Machine')
        [Environment]::GetEnvironmentVariable('Path', 'User')
    )
    $env:Path = ($paths -split ';' | Where-Object { $_ } | Select-Object -Unique) -join ';'
}

function Install-SetupPackage([string]$PackageId) {
    $winget = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue
    if (-not $winget) {
        throw "WinGet is required to install $PackageId. Install or update App Installer from Microsoft Store, then rerun setup."
    }
    $PSNativeCommandUseErrorActionPreference = $false
    & $winget.Source install --id $PackageId --exact --source winget --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { throw "WinGet could not install $PackageId (exit code $LASTEXITCODE)." }
    Update-SetupPath
}

function Find-SetupPowerShell {
    $PSNativeCommandUseErrorActionPreference = $false
    foreach ($command in (Get-Command pwsh.exe -CommandType Application -All -ErrorAction SilentlyContinue)) {
        $versionOutput = & $command.Source -Version
        if ($LASTEXITCODE -eq 0 -and $versionOutput -match '^PowerShell (\d+\.\d+)') {
            if ([version]$Matches[1] -ge $minimumPowerShell) { return $command.Source }
        }
    }
}

$currentPowerShell = [version]::new($PSVersionTable.PSVersion.Major, $PSVersionTable.PSVersion.Minor)
if ($currentPowerShell -lt $minimumPowerShell) {
    if ($env:OS -ne 'Windows_NT' -or $Action -ne 'setup') {
        throw 'PowerShell 7.2 or later is required. On Windows, run setup first.'
    }

    Update-SetupPath
    $pwsh = Find-SetupPowerShell
    if (-not $pwsh) {
        Install-SetupPackage 'Microsoft.PowerShell'
        $pwsh = Find-SetupPowerShell
        if (-not $pwsh) { throw 'PowerShell 7.2 or later is not on PATH. Open a new terminal and rerun setup.' }
    }

    $setupArgs = @()
    if ($PythonPath) { $setupArgs += @('-PythonPath', $PythonPath) }
    & $pwsh -NoProfile -ExecutionPolicy Bypass -File $PSCommandPath setup @setupArgs
    exit $LASTEXITCODE
}

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$rootKey = $root.Replace('\', '/')
if ($IsWindows) { $rootKey = $rootKey.ToLowerInvariant() }
$hash = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($rootKey)))
$project = 'distdb-' + $hash.Substring(0, 12).ToLowerInvariant()
$context = if ($IsWindows) { 'desktop-linux' } else { 'default' }
$docker = @('--context', $context)
$compose = $docker + @('compose', '--project-name', $project, '--project-directory', $root, '-f', (Join-Path $root 'compose.yaml'))
$git = @('-c', "safe.directory=$($root.Replace('\', '/'))", '-c', 'core.fsmonitor=false', '-C', $root)
$gitMetadata = Join-Path $root '.git'
$envFile = Join-Path $root '.env'
$runtime = Join-Path $root '.dev'
$stateFile = Join-Path $runtime 'state.json'
$python = if ($IsWindows) { Join-Path $root '.venv/Scripts/python.exe' } else { Join-Path $root '.venv/bin/python' }

function Read-Ports {
    $ports = [ordered]@{ api = 0; sql = 0; stats = 0 }
    if ($Demo) { return [ordered]@{ api = 8000; sql = 26257; stats = 8404 } }
    if (-not (Test-Path -LiteralPath $envFile)) { return $ports }

    $seen = @{}
    foreach ($line in Get-Content -LiteralPath $envFile) {
        if ($line -notmatch '^\s*DISTDB_(API|SQL|STATS)_PORT\s*=(.*)$') { continue }
        $key = $Matches[1].ToLowerInvariant()
        $text = ($Matches[2] -split '#', 2)[0].Trim()
        $value = 0
        if ($seen.ContainsKey($key) -or -not [int]::TryParse($text, [ref]$value) -or $value -lt 0 -or $value -gt 65535) {
            throw "Use one integer between 0 and 65535 for DISTDB_$($key.ToUpperInvariant())_PORT in $envFile."
        }
        $ports[$key] = $value
        $seen[$key] = $true
    }
    $fixed = @($ports.Values | Where-Object { $_ -ne 0 })
    if ($fixed.Count -ne @($fixed | Select-Object -Unique).Count) {
        throw "API, SQL, and stats need distinct ports in $envFile."
    }
    return $ports
}

function Get-LocalEngine {
    $endpoint = & docker context inspect $context --format '{{.Endpoints.docker.Host}}' 2>$null
    if ($LASTEXITCODE -ne 0 -or $endpoint -notmatch '^(unix:///|npipe:////\./pipe/)') {
        throw "Docker context '$context' must point to a local engine."
    }
    $engine = & docker @docker info --format '{{.ServerVersion}} {{.OSType}}' 2>$null
    if ($LASTEXITCODE -ne 0 -or $engine -notmatch ' linux$') {
        throw "Docker's local Linux engine is unavailable in context '$context'. Check that it is running and this session can access it."
    }
    return $engine
}

function Invoke-Compose {
    & docker @compose @args
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose $($args[0]) failed with exit code $LASTEXITCODE." }
}

function Get-ProxyPort([int]$ContainerPort) {
    $binding = & docker @compose port haproxy $ContainerPort 2>$null
    if ($LASTEXITCODE -eq 0 -and $binding -match '^127\.0\.0\.1:(\d+)$') {
        return [int]$Matches[1]
    }
}

function Read-State {
    if (-not (Test-Path -LiteralPath $stateFile)) { return }
    $state = Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json -AsHashtable
    if ($state['project'] -ne $project -or $state['instance'] -notmatch '^[a-f0-9]{32}$') {
        throw "The API state at $stateFile does not belong to this worktree."
    }
    return $state
}

function Get-ApiProcess($State) {
    if (-not $State) { return }
    $process = Get-Process -Id $State.pid -ErrorAction SilentlyContinue
    if ($process -and -not $process.HasExited -and
        $process.StartTime.ToUniversalTime().Ticks.ToString() -eq $State.startedTicks) {
        return $process
    }
}

function Get-ApiPort($State) {
    $portFile = Join-Path $runtime "api-$($State.instance).port"
    if (Test-Path -LiteralPath $portFile) {
        return [int](Get-Content -LiteralPath $portFile -Raw)
    }
}

function Test-Api($State, [int]$Port) {
    if (-not $Port) { return $false }
    try {
        $response = Invoke-WebRequest "http://127.0.0.1:$Port/health/ready" -NoProxy -TimeoutSec 10 -SkipHttpErrorCheck
        return ($response.StatusCode -eq 200 -and $response.Headers['X-DistDB-Instance'] -contains $State.instance)
    } catch {
        return $false
    }
}

function Stop-Api($State) {
    if (-not $State) { return }
    $process = Get-ApiProcess $State
    if ($process) {
        try { $process.Kill($true) } catch [InvalidOperationException] {
            if (-not $process.HasExited) { throw }
        }
        if (-not $process.WaitForExit(10000)) { throw 'The owned API process did not stop.' }
    }
    [IO.File]::Delete((Join-Path $runtime "api-$($State.instance).port"))
    [IO.File]::Delete((Join-Path $runtime "api-$($State.instance).tmp"))
    [IO.File]::Delete($stateFile)
}

function Wait-Api($State) {
    $until = [DateTime]::UtcNow.AddSeconds(30)
    while ([DateTime]::UtcNow -lt $until) {
        if (-not (Get-ApiProcess $State)) { break }
        $port = Get-ApiPort $State
        if (Test-Api $State $port) { return $port }
        Start-Sleep -Milliseconds 300
    }
    throw "API did not become ready. See $(Join-Path $runtime 'api.stderr.log')."
}

function Write-Endpoints($State, [int]$Port) {
    "Worktree: $root"
    "Compose project: $project"
    "Swagger: http://127.0.0.1:$Port/docs"
    "SQL: 127.0.0.1:$($State.sqlPort)"
    "HAProxy stats: http://127.0.0.1:$($State.statsPort)/"
}

function Initialize-Worktree {
    if ($IsWindows) {
        Update-SetupPath
        $packages = [ordered]@{ git = 'Git.Git'; uv = 'astral-sh.uv' }
        foreach ($tool in $packages.Keys) {
            if (Get-Command $tool -CommandType Application -ErrorAction SilentlyContinue) { continue }
            Install-SetupPackage $packages[$tool]
            if (-not (Get-Command $tool -CommandType Application -ErrorAction SilentlyContinue)) {
                throw "$tool is not on PATH. Open a new terminal and rerun setup."
            }
        }
    }

    if (-not (Test-Path -LiteralPath $envFile)) {
        [IO.File]::Copy((Join-Path $root '.env.example'), $envFile)
    }
    $interpreter = if ($PythonPath) { $PythonPath } elseif (Test-Path -LiteralPath $python) { $python } else { '3.12' }
    & uv --no-config sync --locked --python $interpreter --link-mode copy
    if ($LASTEXITCODE -ne 0) { throw "uv could not synchronize the worktree environment at $python." }
    "Python environment: $python"
    "Local settings: $envFile"
}

function Send-StartupEvent([string]$Title) {
    $viewer = Join-Path $runtime 'viewer.json'
    if (!(Test-Path -LiteralPath $viewer)) { return }
    try {
        $sink = Get-Content -Raw -LiteralPath $viewer | ConvertFrom-Json
        $body = @{ stage='system'; title=$Title; data=@{ project=$project } } | ConvertTo-Json
        $null = Invoke-RestMethod "http://127.0.0.1:$([int]$sink.port)/capture" -Method Post -Body $body -ContentType 'application/json' -Headers @{'X-Token'=$sink.token} -NoProxy -TimeoutSec 2
    } catch { Write-Verbose 'Viewer unavailable' }
}

function Start-Worktree($Ports) {
    Send-StartupEvent 'Checking Docker engine'
    $null = Get-LocalEngine
    if (-not (Test-Path -LiteralPath $python)) { throw 'Run setup to prepare this worktree first.' }
    $state = Read-State
    $process = Get-ApiProcess $state
    if ($process -and
        ($state.requestedApi -ne $Ports.api -or $state.requestedSql -ne $Ports.sql -or $state.requestedStats -ne $Ports.stats)) {
        throw 'This worktree is already running with different port settings. Run down before changing them.'
    }

    Send-StartupEvent 'Starting Compose services'
    Invoke-Compose up -d --pull missing
    Send-StartupEvent 'Compose started. Waiting for SQL and schema initialization'
    $sqlPort = Get-ProxyPort 26257
    $statsPort = Get-ProxyPort 8404
    if (-not $sqlPort -or -not $statsPort) { throw 'HAProxy is missing its SQL or stats loopback binding.' }
    "Initializing the banking schema through HAProxy on 127.0.0.1:$sqlPort. Fresh volumes can take several minutes."
    & $python -E -s -m app.main initialize-schema $sqlPort $SqlTimeoutSeconds
    if ($LASTEXITCODE -ne 0) {
        Invoke-Compose ps --all
        Invoke-Compose logs --tail 8 init roach1
        throw 'The banking schema did not become ready through HAProxy.'
    }
    if ($process -and $state.sqlPort -eq $sqlPort -and $state.statsPort -eq $statsPort) {
        $port = Get-ApiPort $state
        if (Test-Api $state $port) {
            Write-Endpoints $state $port
            return
        }
    }
    Stop-Api $state

    Send-StartupEvent 'Schema initialized. Starting API'
    $instance = [Guid]::NewGuid().ToString('n')
    $launch = @{
        FilePath = $python
        ArgumentList = @('-E', '-s', '-m', 'app.main', 'serve', $Ports.api, $sqlPort, $instance)
        WorkingDirectory = $root
        RedirectStandardOutput = (Join-Path $runtime 'api.stdout.log')
        RedirectStandardError = (Join-Path $runtime 'api.stderr.log')
        PassThru = $true
    }
    if ($IsWindows) { $launch.WindowStyle = 'Hidden' }
    else {
        $launch.FilePath = 'nohup'
        $launch.ArgumentList = @('"' + $python.Replace('"', '\"') + '"') + $launch.ArgumentList
    }
    $process = Start-Process @launch
    $state = [ordered]@{
        project = $project
        instance = $instance
        pid = $process.Id
        startedTicks = $process.StartTime.ToUniversalTime().Ticks.ToString()
        sqlPort = $sqlPort
        statsPort = $statsPort
        requestedApi = $Ports.api
        requestedSql = $Ports.sql
        requestedStats = $Ports.stats
    }
    $pending = "$stateFile.tmp"
    try {
        [IO.File]::WriteAllText($pending, ($state | ConvertTo-Json))
        [IO.File]::Move($pending, $stateFile, $true)
        $port = Wait-Api $state
    } catch {
        Stop-Api $state
        throw
    } finally {
        [IO.File]::Delete($pending)
    }
    Write-Endpoints $state $port
}

function Show-Doctor($Ports) {
    $problems = [Collections.Generic.List[string]]::new()
    $installed = [ordered]@{ git = $false; uv = $null; docker = $null; compose = $null; engine = $null; python = $null }
    $installed.git = [bool](Get-Command git -CommandType Application -ErrorAction SilentlyContinue)
    if (-not $installed.git) {
        $problems.Add('Git is missing from PATH.')
    } elseif (Test-Path -LiteralPath $gitMetadata) {
        $top = & git @git rev-parse --show-toplevel 2>$null
        $installed.git = ($LASTEXITCODE -eq 0 -and $top -eq $root.Replace('\', '/'))
        if (-not $installed.git) { $problems.Add('Git cannot identify this directory as the worktree root.') }
    }
    if (Get-Command uv -ErrorAction SilentlyContinue) { $installed.uv = & uv --version }
    else { $problems.Add('uv is missing from PATH.') }
    if (Test-Path -LiteralPath $python) {
        $installed.python = & $python -E --version
        if ($LASTEXITCODE -ne 0 -or $installed.python -notmatch '^Python 3\.12\.') {
            $problems.Add('The worktree Python is unavailable or is outside the 3.12 series. Run setup.')
        }
    } else { $problems.Add('The worktree .venv is missing. Run setup.') }
    if (-not (Test-Path -LiteralPath $envFile)) { $problems.Add('The worktree .env is missing. Run setup.') }

    $sqlPort = $null
    $statsPort = $null
    if (Get-Command docker -ErrorAction SilentlyContinue) {
        $installed.docker = & docker --version 2>$null
        $installed.compose = & docker @docker compose version 2>$null
        if ($LASTEXITCODE -ne 0) { $problems.Add('The Docker Compose plugin is unavailable.') }
        try {
            $installed.engine = Get-LocalEngine
            $sqlPort = Get-ProxyPort 26257
            $statsPort = Get-ProxyPort 8404
        } catch { $problems.Add($_.Exception.Message) }
    } else { $problems.Add('Docker is missing from PATH.') }

    $state = Read-State
    $apiPort = if (Get-ApiProcess $state) { Get-ApiPort $state }
    $active = [ordered]@{ api = $apiPort; sql = $sqlPort; stats = $statsPort }
    $listeners = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
    foreach ($role in $Ports.Keys) {
        if ($Ports[$role] -and $Ports[$role] -ne $active[$role] -and $listeners.Port -contains $Ports[$role]) {
            $problems.Add("The requested $role port $($Ports[$role]) is already in use.")
        }
    }
    $sqlReady = $false
    if ($sqlPort -and $installed.python -match '^Python 3\.12\.') {
        $null = & $python -B -E -s -m app.main wait-for-sql $sqlPort 0
        $sqlReady = $LASTEXITCODE -eq 0
    }
    $apiReady = $apiPort -and (Test-Api $state $apiPort)
    $result = [ordered]@{
        worktree = $root
        composeProject = $project
        dockerContext = $context
        envFile = $envFile
        tools = $installed
        requestedPorts = $Ports
        activePorts = $active
        sqlReady = $sqlReady
        apiReady = $apiReady
        apiUrl = if ($apiPort) { "http://127.0.0.1:$apiPort" }
        problems = $problems.ToArray()
    }
    if ($Json) { Write-Output ($result | ConvertTo-Json -Depth 5) }
    else {
        Write-Output "Worktree: $root"
        Write-Output "Compose project: $project ($context)"
        Write-Output "Settings: $envFile"
        foreach ($tool in $installed.Keys) { Write-Output "$($tool): $($installed[$tool])" }
        foreach ($role in $Ports.Keys) { Write-Output "$($role) port: requested $($Ports[$role]), active $($active[$role])" }
        Write-Output "SQL ready: $sqlReady"
        Write-Output "API ready: $apiReady"
        if ($result.apiUrl) { Write-Output "Swagger: $($result.apiUrl)/docs" }
        foreach ($problem in $problems) { Write-Output "Problem: $problem" }
    }
    if ($problems.Count) { $script:exitCode = 1 }
}

function Assert-WorktreeBindings([int]$ApiPort) {
    $proxyId = Invoke-Compose ps -q haproxy
    $nodeIds = @(Invoke-Compose ps -q roach1 roach2 roach3)
    if (-not $proxyId -or $nodeIds.Count -ne 3) { throw 'Expected a running proxy and three database nodes.' }
    $proxyPorts = & docker @docker inspect --format '{{json .NetworkSettings.Ports}}' $proxyId
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect the running HAProxy port bindings.' }
    $bindings = $proxyPorts | ConvertFrom-Json -AsHashtable
    if (@($bindings.Values | Where-Object { $_ }).Count -ne 2) {
        throw 'HAProxy should publish exactly two ports.'
    }
    foreach ($target in @('26257/tcp', '8404/tcp')) {
        $binding = $bindings[$target]
        if ($binding.Count -ne 1 -or $binding[0].HostIp -ne '127.0.0.1') {
            throw "HAProxy $target must be published only on IPv4 loopback."
        }
    }
    $nodePorts = & docker @docker inspect --format '{{json .NetworkSettings.Ports}}' @nodeIds
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect the running CockroachDB port bindings.' }
    foreach ($line in $nodePorts) {
        $published = ($line | ConvertFrom-Json -AsHashtable).Values | Where-Object { $_ }
        if ($published) { throw 'CockroachDB nodes must use the private Compose network.' }
    }
    $apiListeners = @([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() |
        Where-Object { $_.Port -eq $apiPort })
    if (-not $apiListeners.Count -or ($apiListeners | Where-Object { $_.Address.ToString() -ne '127.0.0.1' })) {
        throw 'The API must listen only on IPv4 loopback.'
    }
    if (Test-Path -LiteralPath $gitMetadata) {
        & git @git check-ignore --quiet -- .env
        if ($LASTEXITCODE -ne 0) { throw 'The worktree .env must be ignored by Git.' }
    }
}

function Invoke-TestFile {
    $null = Get-LocalEngine
    $state = Read-State
    if (-not (Get-ApiProcess $state)) { throw "Run up before $Action so the test can reach the worktree API." }
    $apiPort = Wait-Api $state
    if ($Action -eq 'check') { Assert-WorktreeBindings $apiPort }

    $env:DISTDB_CHECK_API_URL = "http://127.0.0.1:$apiPort"
    $env:DISTDB_CHECK_INSTANCE = $state.instance
    $env:DISTDB_CHECK_SQL_PORT = [string]$state.sqlPort
    $env:DISTDB_CHECK_STATS_PORT = [string]$state.statsPort
    $env:DISTDB_CHECK_DOCKER_CONTEXT = $context
    $env:DISTDB_CHECK_COMPOSE_PROJECT = $project

    $test = if ($Action -eq 'check') { 'boilerplate' } else { $Action.Replace('-', '_') }
    "Running $Action against $env:DISTDB_CHECK_API_URL"
    $PSNativeCommandUseErrorActionPreference = $false
    $output = [Collections.Generic.List[string]]::new()
    & $python -u -E -s -m pytest -p no:cacheprovider --capture=tee-sys "tests/test_$test.py" 2>&1 | ForEach-Object {
        $line = $_.ToString()
        $output.Add($line)
        $line
    }
    $pytestExitCode = $LASTEXITCODE
    $result = [ordered]@{
        action = $Action
        finishedAt = [DateTime]::UtcNow.ToString('o')
        exitCode = $pytestExitCode
        output = $output -join [Environment]::NewLine
    }
    $resultDirectory = Join-Path $runtime 'presentation'
    $resultFile = Join-Path $resultDirectory "$Action.js"
    $pending = "$resultFile.tmp"
    try {
        [IO.Directory]::CreateDirectory($resultDirectory) | Out-Null
        $jsonResult = $result | ConvertTo-Json -Compress -EscapeHandling EscapeHtml
        [IO.File]::WriteAllText($pending, "showTestResult($jsonResult);")
        [IO.File]::Move($pending, $resultFile, $true)
    } finally {
        [IO.File]::Delete($pending)
    }
    if ($pytestExitCode -ne 0) { throw "$Action failed." }
    "$Action passed."
}

$environmentKeys = @('COMPOSE_DISABLE_ENV_FILE', 'DISTDB_SQL_PORT', 'DISTDB_STATS_PORT',
    'DISTDB_CHECK_API_URL', 'DISTDB_CHECK_INSTANCE', 'DISTDB_CHECK_SQL_PORT',
    'DISTDB_CHECK_STATS_PORT', 'DISTDB_CHECK_DOCKER_CONTEXT', 'DISTDB_CHECK_COMPOSE_PROJECT')
$inherited = [Environment]::GetEnvironmentVariables('Process')
$environmentKeys += @($inherited.Keys | Where-Object {
    $_ -match '^(COMPOSE_|PG[A-Z_]|GIT_(DIR|WORK_TREE|INDEX_FILE|COMMON_DIR)$|DOCKER_(HOST|CONTEXT|TLS_VERIFY|CERT_PATH)$|DISTDB_(API|SQL|STATS)_PORT$|UV_(PROJECT|PROJECT_ENVIRONMENT|WORKING_DIR)$|VIRTUAL_ENV$|PYTEST_(ADDOPTS|PLUGINS)$)'
})
$keyComparer = if ($IsWindows) { [StringComparer]::OrdinalIgnoreCase } else { [StringComparer]::Ordinal }
$savedEnvironment = [Collections.Generic.Dictionary[string, object]]::new($keyComparer)
foreach ($key in $environmentKeys) {
    if ($savedEnvironment.ContainsKey($key)) { continue }
    $savedEnvironment[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
    [Environment]::SetEnvironmentVariable($key, $null, 'Process')
}

$exitCode = 0
$lock = $null
Push-Location -LiteralPath $root
try {
    $env:COMPOSE_DISABLE_ENV_FILE = '1'
    if ($Action -in @('doctor', 'up')) {
        $ports = Read-Ports
        $env:DISTDB_SQL_PORT = [string]$ports.sql
        $env:DISTDB_STATS_PORT = [string]$ports.stats
    }
    if ($Action -ne 'doctor') {
        [IO.Directory]::CreateDirectory($runtime) | Out-Null
        try {
            $lock = [IO.File]::Open((Join-Path $runtime 'lifecycle.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
        } catch [IO.IOException] {
            throw 'Another command is changing this worktree. Wait for it to finish.'
        }
    }
    switch ($Action) {
        'doctor' { Show-Doctor $ports }
        'setup' { Initialize-Worktree }
        'up' { Start-Worktree $ports }
        'down' {
            Stop-Api (Read-State)
            $null = Get-LocalEngine
            Invoke-Compose down
        }
        default { Invoke-TestFile }
    }
} catch {
    $exitCode = 1
    if ($Action -eq 'doctor' -and $Json) {
        [ordered]@{ worktree = $root; composeProject = $project; problems = @($_.Exception.Message) } |
            ConvertTo-Json -Depth 4
    } else { Write-Error $_ -ErrorAction Continue }
} finally {
    if ($lock) { $lock.Dispose() }
    Pop-Location
    foreach ($key in $savedEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($key, $savedEnvironment[$key], 'Process')
    }
}
exit $exitCode
