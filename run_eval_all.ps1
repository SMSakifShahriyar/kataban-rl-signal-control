$ErrorActionPreference = "Stop"

$env:SUMO_HOME = "C:\Program Files (x86)\Eclipse\Sumo"
$env:Path = "$env:SUMO_HOME\bin;$env:Path"
$env:PYTHONPATH = "$env:SUMO_HOME\tools"

$logDir = "outputs\eval_all\logs"
if (!(Test-Path $logDir)) {
    New-Item -ItemType Directory -Path $logDir | Out-Null
}

python run_eval_all.py 2>&1 | Tee-Object -FilePath "$logDir\run_eval_all_console.log"
