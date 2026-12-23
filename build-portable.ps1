$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$assets = Join-Path $PSScriptRoot (".venv/build-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $assets | Out-Null
try {
    python -m poe2craft --db "$assets/poe2.sqlite3" import-reference "reference/PoE-Craft-main/PoE-Craft-main/scraper/out" --bow-profile 1.0
    if ($LASTEXITCODE) { throw 'Catalog import failed' }
    python -m PyInstaller --noconfirm --windowed --onefile --name PoE2-Bow --distpath portable-out --workpath $assets --specpath $assets --collect-data poe2craft --add-data "$assets/poe2.sqlite3:." --add-data "$PSScriptRoot/examples/heavy-bow-65.txt:." portable.py
    if ($LASTEXITCODE) { throw 'Build failed' }
    $test = Start-Process -FilePath (Join-Path $PSScriptRoot 'portable-out/PoE2-Bow.exe') -ArgumentList '--self-test' -Wait -PassThru
    if ($test.ExitCode -ne 0) {
        if (Test-Path 'portable-out/PoE2-Bow.test-error.txt') { Get-Content 'portable-out/PoE2-Bow.test-error.txt' }
        throw 'Portable self-test failed'
    }
} finally {
    $resolved = (Resolve-Path -LiteralPath $assets).Path
    if ($resolved -eq $assets -and (Split-Path $resolved -Parent) -eq (Join-Path $PSScriptRoot '.venv') -and
        (Split-Path $resolved -Leaf) -match '^build-[0-9a-f-]{36}$' -and !(Get-Item -LiteralPath $resolved).LinkType) {
        Remove-Item -LiteralPath $resolved -Force -Recurse
    }
}
