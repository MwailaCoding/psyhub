<#
.SYNOPSIS
    PsychHub Local Database Management CLI for Windows PowerShell.
.DESCRIPTION
    Provides operational commands to start, stop, migrate, seed, verify, test, 
    backup, and restore the local PostgreSQL database on localhost:5432.
.EXAMPLE
    .\manage_db.ps1 status
    .\manage_db.ps1 migrate
    .\manage_db.ps1 seed
    .\manage_db.ps1 test
    .\manage_db.ps1 backup
#>

param (
    [Parameter(Position=0, Mandatory=$false)]
    [ValidateSet("setup", "start", "stop", "restart", "status", "migrate", "seed", "verify", "test", "backup", "restore")]
    [string]$Command = "status",

    [Parameter(Mandatory=$false)]
    [string]$BackupFile = ""
)

$ErrorActionPreference = "Stop"

# Configuration
$DatabaseDir = $PSScriptRoot
$PythonExe = Join-Path $DatabaseDir "venv\Scripts\python.exe"
$AlembicExe = Join-Path $DatabaseDir "venv\Scripts\alembic.exe"
$PytestExe = Join-Path $DatabaseDir "venv\Scripts\pytest.exe"
$PgBinDir = "C:\Program Files\PostgreSQL\18\bin"

# Load .env file
$EnvFile = Join-Path $DatabaseDir ".env"
if (Test-Path $EnvFile) {
    Get-Content $EnvFile | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $parts = $line.Split("=", 2)
            [System.Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), "Process")
        }
    }
}

$HostName = if ($env:PGHOST) { $env:PGHOST } else { "localhost" }
$Port = if ($env:PGPORT) { $env:PGPORT } else { "5432" }
$User = if ($env:PGUSER) { $env:PGUSER } else { "postgres" }
$Password = if ($env:PGPASSWORD) { $env:PGPASSWORD } else { "2030" }
$DbName = if ($env:PGDATABASE) { $env:PGDATABASE } else { "psychhub_db" }

function Show-Header {
    Write-Host "==========================================================" -ForegroundColor Cyan
    Write-Host " PSYCHHUB LOCAL DATABASE CONTROLLER (PostgreSQL $Port)" -ForegroundColor Cyan
    Write-Host " Target Database: $DbName on $HostName" -ForegroundColor Cyan
    Write-Host "==========================================================" -ForegroundColor Cyan
}

function Check-Service {
    $svc = Get-Service -Name "postgresql-x64-18" -ErrorAction SilentlyContinue
    if (-not $svc) {
        $svc = Get-Service | Where-Object { $_.Name -like "*postgres*" } | Select-Object -First 1
    }
    return $svc
}

switch ($Command) {
    "status" {
        Show-Header
        $svc = Check-Service
        if ($svc) {
            Write-Host "Windows Service : $($svc.Name) is $($svc.Status)" -ForegroundColor Green
        } else {
            Write-Host "Windows Service : PostgreSQL service not found in Services." -ForegroundColor Yellow
        }
        
        $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
        if ($conn) {
            Write-Host "TCP Port $Port    : LISTENING (PID: $($conn.OwningProcess))" -ForegroundColor Green
            & $PythonExe (Join-Path $DatabaseDir "scripts\verify_deployed_db.py")
        } else {
            Write-Host "TCP Port $Port    : NOT LISTENING" -ForegroundColor Red
        }
    }

    "start" {
        Show-Header
        $svc = Check-Service
        if ($svc -and $svc.Status -ne "Running") {
            Write-Host "Starting PostgreSQL service $($svc.Name)..."
            Start-Service $svc.Name
            Start-Sleep -Seconds 2
            Write-Host "[OK] Service started." -ForegroundColor Green
        } else {
            Write-Host "[INFO] PostgreSQL is already running or managed as standalone process." -ForegroundColor Green
        }
    }

    "stop" {
        Show-Header
        $svc = Check-Service
        if ($svc -and $svc.Status -eq "Running") {
            Write-Host "Stopping PostgreSQL service $($svc.Name)..."
            Stop-Service $svc.Name
            Write-Host "[OK] Service stopped." -ForegroundColor Yellow
        } else {
            Write-Host "[INFO] PostgreSQL is not running as a Windows service." -ForegroundColor Yellow
        }
    }

    "restart" {
        Show-Header
        $svc = Check-Service
        if ($svc) {
            Write-Host "Restarting PostgreSQL service $($svc.Name)..."
            Restart-Service $svc.Name
            Start-Sleep -Seconds 2
            Write-Host "[OK] Service restarted." -ForegroundColor Green
        } else {
            Write-Host "[INFO] Cannot restart service: service not detected." -ForegroundColor Yellow
        }
    }

    "setup" {
        Show-Header
        Write-Host "Executing full local setup sequence..." -ForegroundColor Yellow
        & $PythonExe (Join-Path $DatabaseDir "scripts\create_local_db.py")
        & $PythonExe (Join-Path $DatabaseDir "scripts\setup_roles.py") --host $HostName --port $Port --user $User --password $Password --dbname $DbName
        & $AlembicExe -c (Join-Path $DatabaseDir "alembic.ini") upgrade head
        & $PythonExe -c "from psychhub_db.security.apply_rls import apply_rls; apply_rls('postgresql://$($User):$($Password)@$($HostName):$($Port)/$($DbName)')"
        & $PythonExe (Join-Path $DatabaseDir "src\psychhub_db\seeds\run_seeds.py")
        Write-Host "[OK] Setup completed successfully!" -ForegroundColor Green
    }

    "migrate" {
        Show-Header
        Write-Host "Applying Alembic migrations to $DbName..." -ForegroundColor Yellow
        Set-Location $DatabaseDir
        & $AlembicExe -c (Join-Path $DatabaseDir "alembic.ini") upgrade head
        Write-Host "[OK] Migrations applied." -ForegroundColor Green
    }

    "seed" {
        Show-Header
        Write-Host "Seeding reference data..." -ForegroundColor Yellow
        & $PythonExe (Join-Path $DatabaseDir "src\psychhub_db\seeds\run_seeds.py")
        Write-Host "[OK] Seeds applied." -ForegroundColor Green
    }

    "verify" {
        Show-Header
        Write-Host "Running comprehensive database audit..." -ForegroundColor Yellow
        & $PythonExe (Join-Path $DatabaseDir "scripts\verify_deployed_db.py")
    }

    "test" {
        Show-Header
        Write-Host "Running 81-test automated suite..." -ForegroundColor Yellow
        Set-Location $DatabaseDir
        & $PytestExe -v
        & $PytestExe "tests/concurrency/challenge_pool.py" -v
    }

    "backup" {
        Show-Header
        $Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
        $BackupDir = Join-Path $DatabaseDir "backups"
        if (-not (Test-Path $BackupDir)) { New-Item -ItemType Directory -Path $BackupDir | Out-Null }
        $OutFile = Join-Path $BackupDir "psychhub_db_$Timestamp.dump"
        
        Write-Host "Creating physical custom-format dump to $OutFile..." -ForegroundColor Yellow
        $env:PGPASSWORD = $Password
        $pgDump = Join-Path $PgBinDir "pg_dump.exe"
        if (Test-Path $pgDump) {
            & $pgDump -h $HostName -p $Port -U $User -F c -b -v -f $OutFile $DbName
            Write-Host "[OK] Backup created: $OutFile" -ForegroundColor Green
        } else {
            Write-Host "[ERROR] pg_dump.exe not found in $PgBinDir" -ForegroundColor Red
        }
    }

    "restore" {
        Show-Header
        if (-not $BackupFile -or -not (Test-Path $BackupFile)) {
            Write-Host "[ERROR] Must specify valid -BackupFile path to restore." -ForegroundColor Red
            return
        }
        Write-Warning "Restoring will overwrite data in $DbName."
        $confirm = Read-Host "Type 'CONFIRM' to proceed with restore"
        if ($confirm -ne "CONFIRM") {
            Write-Host "Restore cancelled." -ForegroundColor Yellow
            return
        }
        $env:PGPASSWORD = $Password
        $pgRestore = Join-Path $PgBinDir "pg_restore.exe"
        if (Test-Path $pgRestore) {
            & $pgRestore -h $HostName -p $Port -U $User -d $DbName -v --clean --if-exists $BackupFile
            Write-Host "[OK] Restore completed from $BackupFile" -ForegroundColor Green
        } else {
            Write-Host "[ERROR] pg_restore.exe not found in $PgBinDir" -ForegroundColor Red
        }
    }
}
