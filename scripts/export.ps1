param(
    [string]$OutputPath = "CodeAlign.zip"
)

$ErrorActionPreference = "Stop"

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ZipPath = if ([System.IO.Path]::IsPathRooted($OutputPath)) {
    $OutputPath
} else {
    Join-Path $ProjectRoot $OutputPath
}

$TempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("CodeAlign-export-" + [System.Guid]::NewGuid().ToString("N"))
$TempProject = Join-Path $TempRoot "CodeAlign"

$ExcludedDirectories = @(
    ".git",
    ".venv",
    ".pytest_cache",
    "__pycache__",
    "node_modules",
    "dist",
    ".vite",
    "venv",
    "build",
    "coverage"
)

$ExcludedFileNames = @(
    ".env",
    ".env.local",
    ".coverage",
    "CodeAlign.zip"
)

function Test-IsExcludedPath {
    param(
        [string]$RelativePath
    )

    $parts = $RelativePath -split '[\\/]+'
    foreach ($part in $parts) {
        if ($ExcludedDirectories -contains $part) {
            return $true
        }
    }

    $fileName = [System.IO.Path]::GetFileName($RelativePath)
    if ($ExcludedFileNames -contains $fileName) {
        return $true
    }
    if ($fileName.EndsWith(".pyc", [System.StringComparison]::OrdinalIgnoreCase)) {
        return $true
    }

    return $false
}

try {
    New-Item -ItemType Directory -Force -Path $TempProject | Out-Null

    Get-ChildItem -LiteralPath $ProjectRoot -Recurse -File -Force |
        ForEach-Object {
            $relativePath = [System.IO.Path]::GetRelativePath($ProjectRoot, $_.FullName)
            if (-not (Test-IsExcludedPath -RelativePath $relativePath)) {
                $destination = Join-Path $TempProject $relativePath
                $destinationDirectory = Split-Path -Parent $destination
                New-Item -ItemType Directory -Force -Path $destinationDirectory | Out-Null
                Copy-Item -LiteralPath $_.FullName -Destination $destination -Force
            }
        }

    if (Test-Path -LiteralPath $ZipPath) {
        Remove-Item -LiteralPath $ZipPath -Force
    }

    Compress-Archive -Path (Join-Path $TempProject "*") -DestinationPath $ZipPath -Force

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
    try {
        $badEntries = @(
            $zip.Entries |
                Where-Object {
                    $entryPath = $_.FullName
                    $entryFileName = [System.IO.Path]::GetFileName($entryPath)
                    $parts = $entryPath -split '/'
                    ($parts | Where-Object { $ExcludedDirectories -contains $_ }).Count -gt 0 -or
                    $ExcludedFileNames -contains $entryFileName -or
                    $entryFileName.EndsWith(".pyc", [System.StringComparison]::OrdinalIgnoreCase)
                } |
                Select-Object -ExpandProperty FullName
        )
    } finally {
        $zip.Dispose()
    }

    if ($badEntries.Count -gt 0) {
        throw "Export verification failed. Excluded entries found: $($badEntries -join ', ')"
    }

    Write-Host "Created clean export: $ZipPath"
    Write-Host "Verified excluded artifacts are not present."
} finally {
    if (Test-Path -LiteralPath $TempRoot) {
        Remove-Item -LiteralPath $TempRoot -Recurse -Force
    }
}
