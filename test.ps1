param(
    [string]$Script = "tests\projection_test.py",
    [string[]]$Inputs = @()
)
$ErrorActionPreference="Stop"
Set-Location -LiteralPath $PSScriptRoot
$work=Join-Path $PSScriptRoot "work"
New-Item -ItemType Directory -Force -Path $work | Out-Null
$env:TEMP=$env:TMP=$work
$env:BLENDER_USER_RESOURCES=Join-Path $work "user"
$env:BLENDER_USER_CONFIG=Join-Path $work "config"
$env:BLENDER_USER_SCRIPTS=Join-Path $work "scripts"
$env:BLENDER_USER_DATAFILES=Join-Path $work "datafiles"
$env:BLENDER_USER_EXTENSIONS=Join-Path $work "extensions"
$env:PYTHONDONTWRITEBYTECODE="1"
$env:BLENDER_USER_CACHE=Join-Path $work "cache"
$blender=if($env:BLENDER_BIN){$env:BLENDER_BIN}else{Join-Path $env:ProgramFiles "Blender Foundation\Blender 5.1\blender.exe"}
# Windows PowerShell can promote stderr warnings from a redirected native
# command to terminating errors. Use Blender's process status for this call.
$ErrorActionPreference = 'Continue'
& $blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python $Script -- @Inputs
exit $LASTEXITCODE
