<# Prueba el instalador de punta a punta: instala, arranca, usa Agent3D, instala encima, desinstala y mira qué queda.

    powershell -ExecutionPolicy Bypass -File probar.ps1 -Instalador Agent3D-Instalar-X.exe [-Limpio] [-Descargas]

-Limpio exige un Windows recién puesto (sin Python, Node ni las bibliotecas de Microsoft) y prueba también accesos y registro. Sin él, usa una carpeta aparte
y no toca los accesos ni el Agent3D que ya haya. #>
param([Parameter(Mandatory)][string]$Instalador, [switch]$Limpio, [switch]$Descargas, [string]$Trabajo = (Join-Path $env:TEMP 'prueba-agent3d'))
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$carpeta = if ($Limpio) { Join-Path $env:LOCALAPPDATA 'Programs\Agent3D' } else { Join-Path $Trabajo 'programa' }
$casa = if ($Limpio) { Join-Path $env:USERPROFILE 'Agent3D' } else { Join-Path $Trabajo 'casa' }
$puerto = if ($Limpio) { 8100 } else { 8190 }
$ficha = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Agent3D'
$menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Agent3D.lnk'

function Paso($texto) { Write-Host "== $texto" }
function Exige($vale, $texto) { if (-not $vale) { throw "FALLA $texto" }; Write-Host "  bien  $texto" }
function Lanza($exe, $con) {
    $p = Start-Process $exe -ArgumentList $con -PassThru
    $null = $p.Handle  # Sin esto, Windows PowerShell olvida el código de salida
    if (-not $p.WaitForExit(600000)) { $p.Kill(); throw "FALLA $exe $con no acabó en 10 minutos" }
    if ($p.ExitCode) { throw "FALLA $exe $con salió con $($p.ExitCode)" }
}
function Instala { $con = @('/silencioso'); if (-not $Limpio) { $con += '/sin-accesos', '/carpeta', "`"$carpeta`"" }; $t = Get-Date; Lanza $Instalador $con; Write-Host ("  instalado en {0:n0} s" -f ((Get-Date) - $t).TotalSeconds) }
function Arranca {
    $t = Get-Date
    $script:bandeja = Start-Process (Join-Path $carpeta 'Agent3D.exe') '/sin-navegador' -PassThru
    while ($true) {
        try { $null = Invoke-WebRequest "http://127.0.0.1:$puerto/api/health" -UseBasicParsing -TimeoutSec 2; break } catch { }
        if ($bandeja.HasExited -or ((Get-Date) - $t).TotalSeconds -gt 180) { throw 'FALLA Agent3D no arranca' }
        Start-Sleep -Milliseconds 300
    }
    Write-Host ("  arrancó en {0:n1} s" -f ((Get-Date) - $t).TotalSeconds)
}
function Usa($cuando) {
    $con = @('-I', (Join-Path $PSScriptRoot 'probar.py'), "http://127.0.0.1:$puerto/", (Join-Path $carpeta 'app\examples'), $cuando)
    if ($Descargas) { $con += '--con-descargas' }
    & (Join-Path $carpeta 'python\python.exe') @con
    if ($LASTEXITCODE) { throw 'FALLA al usarlo' }
}
function Cierra {
    Lanza (Join-Path $carpeta 'Agent3D.exe') @('/cerrar')
    Exige ($bandeja.WaitForExit(30000)) 'se cierra cuando se le pide'
    Start-Sleep 1
    Exige (-not (Get-Process python, node -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$carpeta*" })) 'no deja procesos detrás'
}

if (-not $Limpio -and (Test-Path $Trabajo)) { throw "Ya existe $Trabajo. Bórrala o elige otra con -Trabajo." }
$antes = $env:AGENT3D_HOME, $env:AGENT3D_PORT, $env:AGENT3D_NO_DOWNLOADS
try {
    if ($Limpio) {
        Paso 'El equipo está limpio'
        foreach ($n in 'python', 'node', 'uv', 'git') { Exige (-not (Get-Command $n -ErrorAction SilentlyContinue)) "no hay $n" }
        foreach ($n in 'msvcp140.dll', 'vcomp140.dll') { Exige (-not (Test-Path "$env:SystemRoot\System32\$n")) "no está $n" }
    } else { $env:AGENT3D_HOME = $casa; $env:AGENT3D_PORT = "$puerto" }
    if (-not $Descargas) { $env:AGENT3D_NO_DOWNLOADS = '1' }
    Paso 'Instalar'; Instala
    if ($Limpio) { Exige (Test-Path $ficha) 'sale en Aplicaciones de Windows'; Exige (Test-Path $menu) 'está en el menú Inicio' }
    Paso 'Arrancar y usar'; Arranca; Usa 'antes'
    Paso 'Instalar encima, con Agent3D abierto'; Instala
    Exige ($bandeja.WaitForExit(30000)) 'cerró el que estaba abierto'
    Arranca; Usa 'despues'; Cierra
    Paso 'Desinstalar'
    Lanza (Join-Path $carpeta 'Agent3D.exe') @('/desinstalar', '/silencioso')
    for ($i = 0; $i -lt 60 -and (Test-Path $carpeta); $i++) { Start-Sleep 1 }
    Exige (-not (Test-Path $carpeta)) 'no queda la carpeta del programa'
    Exige (Get-ChildItem $casa -Recurse -Filter 'prueba-instalador.a3d') 'los proyectos siguen ahí'
    if ($Limpio) { Exige (-not (Test-Path $ficha)) 'ya no sale en Aplicaciones'; Exige (-not (Test-Path $menu)) 'ya no está en el menú Inicio' }
    Write-Host 'TODO BIEN'
} catch {
    Write-Host $_
    $registro = Join-Path $casa 'registro.txt'
    if (Test-Path $registro) { Write-Host '--- registro.txt'; Get-Content $registro -Tail 60 -Encoding UTF8 }
    if ($bandeja -and -not $bandeja.HasExited) { $bandeja.Kill() }
    exit 1
} finally { $env:AGENT3D_HOME, $env:AGENT3D_PORT, $env:AGENT3D_NO_DOWNLOADS = $antes }
