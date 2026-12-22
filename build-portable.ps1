$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$target = 'portable-out/PoE2-Clipboard'
if (Test-Path $target) { throw 'Move the previous portable folder to protect saved sessions.' }
python -m PyInstaller --windowed --onedir --name PoE2-Clipboard --distpath portable-out --workpath portable-out/build --specpath portable-out --collect-data poe2craft portable.py
if ($LASTEXITCODE) { throw 'Build failed' }
python -m poe2craft --db "$target/poe2.sqlite3" import-reference "reference/PoE-Craft-main/PoE-Craft-main/scraper/out"
if ($LASTEXITCODE) { throw 'Catalog import failed' }
python -m poe2craft --db "$target/poe2.sqlite3" advise examples/fanatic-bow-normal.txt examples/bow-alchemy-restart.json --start --summary
if ($LASTEXITCODE) { throw 'Demo failed' }
Copy-Item examples/heavy-bow-65.txt,examples/fanatic-bow-normal.txt,START-PL.txt $target
Compress-Archive -Path $target -DestinationPath "$target.zip" -Force
