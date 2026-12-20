param(
    [ValidateSet("sync", "push-local", "pull-remote")]
    [string]$Mode = "sync",
    [Parameter(Mandatory = $true)]
    [string]$InstallationId
)

$ErrorActionPreference = "Stop"

$PrivateSync = "/sdcard/Android/data/org.fcitx.fcitx5.android/files/data/rime/sync"
$PublicSync = "/storage/emulated/0/Documents/RimeSync/sync"

function Invoke-AdbShell {
    param([Parameter(Mandatory = $true)][string]$Script)
    adb shell $Script
    if ($LASTEXITCODE -ne 0) {
        throw "adb shell failed with exit code $LASTEXITCODE"
    }
}

$devices = adb devices | Select-String -Pattern "	device$"
if (@($devices).Count -ne 1) {
    adb devices -l
    throw "Expected exactly one authorized Android device."
}

Invoke-AdbShell "mkdir -p '$PrivateSync' '$PublicSync'"

if ($Mode -eq "sync" -or $Mode -eq "push-local") {
    Invoke-AdbShell @"
set -e
PRIVATE='$PrivateSync'
PUBLIC='$PublicSync'
ID='$InstallationId'
if [ -d "`$PRIVATE/`$ID" ]; then
  rm -rf "`$PUBLIC/`$ID"
  cp -a "`$PRIVATE/`$ID" "`$PUBLIC/"
fi
"@
}

if ($Mode -eq "sync" -or $Mode -eq "pull-remote") {
    Invoke-AdbShell @"
set -e
PRIVATE='$PrivateSync'
PUBLIC='$PublicSync'
ID='$InstallationId'
for path in "`$PUBLIC"/*; do
  [ -d "`$path" ] || continue
  name="`$(basename "`$path")"
  case "`$name" in
    .stfolder|.stversions|"`$ID") continue ;;
  esac
  rm -rf "`$PRIVATE/`$name"
  cp -a "`$path" "`$PRIVATE/"
done
"@
}

Invoke-AdbShell @"
echo '--- public sync snapshots ---'
find '$PublicSync' -maxdepth 2 \( -type d -o -name '*.userdb.txt' -o -name 'installation.yaml' \) -print | sort
echo '--- private sync snapshots ---'
find '$PrivateSync' -maxdepth 2 \( -type d -o -name '*.userdb.txt' -o -name 'installation.yaml' \) -print | sort
"@
