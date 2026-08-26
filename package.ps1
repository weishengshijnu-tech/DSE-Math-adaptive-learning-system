# HKDSE Math System - Packaging Script
$src = Split-Path -Parent $MyInvocation.MyCommand.Path
$dst = "H:\DSE数学刷题系统"

Write-Host ""
Write-Host "=========================================="
Write-Host "  Packaging HKDSE Math System"
Write-Host "=========================================="
Write-Host ""

# Clean previous
if (Test-Path $dst) {
    Write-Host "[i] Removing previous package..."
    Remove-Item $dst -Recurse -Force
}

# Create directories
Write-Host "[1/5] Creating directories..."
$dirs = @(
    "$dst",
    "$dst\backend",
    "$dst\backend\uploads",
    "$dst\frontend",
    "$dst\frontend\css",
    "$dst\frontend\css\lib",
    "$dst\frontend\css\lib\fonts",
    "$dst\frontend\js",
    "$dst\frontend\js\components",
    "$dst\frontend\js\lib",
    "$dst\frontend\js\utils",
    "$dst\frontend\DSE真题"
)
foreach ($d in $dirs) { New-Item -ItemType Directory -Path $d -Force | Out-Null }

# Copy backend
Write-Host "[2/5] Copying backend..."
Copy-Item "$src\backend\*.py" "$dst\backend\" -Force
Copy-Item "$src\backend\*.txt" "$dst\backend\" -Force
Copy-Item "$src\backend\.env" "$dst\backend\" -Force
if (Test-Path "$src\backend\dse_math.db") {
    Copy-Item "$src\backend\dse_math.db" "$dst\backend\dse_math.db" -Force
    Write-Host "       - dse_math.db"
}
if (Test-Path "$src\backend\uploads") {
    $files = Get-ChildItem "$src\backend\uploads" -File
    if ($files.Count -gt 0) {
        Copy-Item "$src\backend\uploads\*" "$dst\backend\uploads\" -Force
        Write-Host "       - uploads/ ($($files.Count) files)"
    }
}

# Copy frontend
Write-Host "[3/5] Copying frontend..."
Copy-Item "$src\frontend\index.html" "$dst\frontend\" -Force
Copy-Item "$src\frontend\css\*.css" "$dst\frontend\css\" -Force
Copy-Item "$src\frontend\css\lib\*.css" "$dst\frontend\css\lib\" -Force
Copy-Item "$src\frontend\css\lib\fonts\*" "$dst\frontend\css\lib\fonts\" -Force
Copy-Item "$src\frontend\js\*.js" "$dst\frontend\js\" -Force
Copy-Item "$src\frontend\js\components\*.js" "$dst\frontend\js\components\" -Force
Copy-Item "$src\frontend\js\lib\*.js" "$dst\frontend\js\lib\" -Force
Copy-Item "$src\frontend\js\utils\*.js" "$dst\frontend\js\utils\" -Force
if (Test-Path "$src\frontend\DSE真题") {
    Copy-Item "$src\frontend\DSE真题\*" "$dst\frontend\DSE真题\" -Recurse -Force
    Write-Host "       - DSE真题/"
}

# Copy startup files
Write-Host "[4/5] Copying startup files..."
Copy-Item "$src\start.bat" "$dst\start.bat" -Force
Copy-Item "$src\README.txt" "$dst\README.txt" -Force

# Clean cache
Write-Host "[5/5] Cleaning up..."
if (Test-Path "$dst\backend\__pycache__") {
    Remove-Item "$dst\backend\__pycache__" -Recurse -Force
}

# Count files
$total = (Get-ChildItem $dst -Recurse -File).Count
$size = [math]::Round((Get-ChildItem $dst -Recurse -File | Measure-Object -Property Length -Sum).Sum / 1MB, 1)

Write-Host ""
Write-Host "=========================================="
Write-Host "  Package created successfully!"
Write-Host "  Location: $dst"
Write-Host "  Files: $total | Size: ${size} MB"
Write-Host "=========================================="
Write-Host ""
