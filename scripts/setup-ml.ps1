param([string]$WheelDirectory)
. "$PSScriptRoot\common.ps1"
$TrainingEnv = Join-Path $Local 'ml-venv'
$TrainingPython = Join-Path $TrainingEnv 'Scripts\python.exe'
if (!(Test-Path $TrainingPython)) {
    Invoke-Checked py.exe -3.13 -m venv $TrainingEnv
}
$Options = @('-m','pip','install','--disable-pip-version-check','--only-binary=:all:')
if ($WheelDirectory) {
    $Options += @('--no-index','--find-links',(Resolve-Path -LiteralPath $WheelDirectory).Path)
}
$Options += @('-r', (Join-Path $Backend 'requirements-ml.txt'))
Invoke-Checked $TrainingPython @Options
Invoke-Checked $TrainingPython -m pip check
Invoke-Checked $TrainingPython -c 'import sklearn; print(sklearn.__version__)'
