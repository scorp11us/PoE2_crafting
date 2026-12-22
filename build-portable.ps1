$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$assets = Join-Path $PSScriptRoot ("portable-out/build/" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $assets | Out-Null
python -m poe2craft --db "$assets/poe2.sqlite3" import-reference "reference/PoE-Craft-main/PoE-Craft-main/scraper/out"
if ($LASTEXITCODE) { throw 'Catalog import failed' }
python -m PyInstaller --windowed --onefile --name PoE2-Bow --distpath portable-out --workpath portable-out/build --specpath portable-out --collect-data poe2craft --add-data "$assets/poe2.sqlite3:." --add-data "$PSScriptRoot/examples/heavy-bow-65.txt:." portable.py
if ($LASTEXITCODE) { throw 'Build failed' }
