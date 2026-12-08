$ErrorActionPreference = 'Stop'
$scanRoot = Join-Path $PSScriptRoot 'dist'
if (Get-NetTCPConnection -LocalPort 8004 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host 'Port 8004 is already in use. Open http://192.168.3.104:8004/'
    exit
}
Write-Host 'Scan: http://192.168.3.104:8004/ (Ctrl+C to stop)'
python (Join-Path $PSScriptRoot 'server.py')
