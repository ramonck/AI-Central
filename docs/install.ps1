# Installs Skynet on this Windows computer, without administrator. Nothing needs to be installed before.
#   irm https://ramonck.github.io/Skynet/install.ps1 | iex
# To connect this computer to a Skynet server you already have:
#   $env:SKYNET_SERVER='https://YOUR-SERVER'; irm https://ramonck.github.io/Skynet/install.ps1 | iex
# It brings its own Python, checked against the sums below, and then runs computer/install.py. SKYNET_SOURCE uses a local copy of the code.
& {
  $ErrorActionPreference = 'Stop'
  $ProgressPreference = 'SilentlyContinue'  # with the bar, Windows PowerShell downloads many times slower
  [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
  $version = '3.13.18'; $build = '20261215'
  if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {
    $system = 'aarch64'; $sum = '5c4f730b340221d5513ca9f6490d85e987b7ea295287534bd03a5b4712e0b6db'
  } else {
    $system = 'x86_64'; $sum = '8eeb270d51cc9cd544cb6c314719f170b251859b61016ec7915494d016ef5932'
  }
  $pythons = Join-Path $env:LOCALAPPDATA 'SkynetPython'
  $place = Join-Path $pythons "$version-$build"
  $python = Join-Path $place 'python.exe'
  $temp = Join-Path ([IO.Path]::GetTempPath()) ('skynet-' + [Guid]::NewGuid().ToString('N'))
  New-Item -ItemType Directory -Force $temp, $pythons | Out-Null
  try {
    if (-not (Test-Path $python)) {
      Write-Host 'Skynet: 1/2 Python'
      $file = Join-Path $temp 'python.tar.gz'
      Invoke-WebRequest -UseBasicParsing -OutFile $file "https://github.com/astral-sh/python-build-standalone/releases/download/$build/cpython-$version%2B$build-$system-pc-windows-msvc-install_only_stripped.tar.gz"
      if ((Get-FileHash $file -Algorithm SHA256).Hash -ne $sum) { throw 'The download of Python is not the expected one. Nothing was installed. Try again.' }
      & "$env:SystemRoot\System32\tar.exe" -xzf $file -C $temp
      if ($LASTEXITCODE) { throw 'Could not unpack Python.' }
      if (Test-Path $place) { Remove-Item -Recurse -Force $place }
      Move-Item (Join-Path $temp 'python') $place
    }
    if ($env:SKYNET_SOURCE) { $source = $env:SKYNET_SOURCE } else {
      Write-Host 'Skynet: 2/2 Skynet'
      $file = Join-Path $temp 'skynet.zip'
      Invoke-WebRequest -UseBasicParsing -OutFile $file 'https://codeload.github.com/ramonck/Skynet/zip/refs/heads/main'
      Expand-Archive $file $temp
      $source = (Get-ChildItem $temp -Directory -Filter 'Skynet-*' | Select-Object -First 1).FullName
    }
    $arguments = @((Join-Path $source 'computer\install.py'), 'setup')
    if ($env:SKYNET_SERVER) { $arguments += $env:SKYNET_SERVER }
    & $python $arguments
    if ($LASTEXITCODE) { throw 'The installation did not finish. The reason is above.' }
    Get-ChildItem $pythons -Directory | Where-Object { $_.FullName -ne $place } | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
  } finally {
    Remove-Item -Recurse -Force $temp -ErrorAction SilentlyContinue
  }
}
