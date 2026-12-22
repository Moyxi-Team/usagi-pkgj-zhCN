<#
  从本机 NPS Browser 缓存导出条目清单，供 merge_names_db.py 生成命名库增量。

  用法（Windows PowerShell，先关闭 NPS Browser 0.95.exe）：
    powershell -ExecutionPolicy Bypass -File tools\i18n\import_nps_cache.ps1 `
        -Cache "D:\NPS0.95\nps.cache" -Out nps_dump.tsv

  输出列：TitleId / ContentId / TitleName / contentType / IsDLC / IsUpdate / IsTheme /
          IsAvatar / IsCompPack / ItsPsx / ItsPsp / ItsPS3 / pkg
#>
param(
  [string]$Cache = 'D:\NPS0.95\nps.cache',
  [string]$Exe   = 'D:\NPS0.95\NPS Browser 0.95.exe',
  [string]$Out   = 'nps_dump.tsv'
)

$ErrorActionPreference = 'Stop'
$OutputEncoding = [Console]::OutputEncoding = [Text.Encoding]::UTF8

if (-not (Test-Path $Cache)) { throw "找不到缓存文件: $Cache" }
if (-not (Test-Path $Exe))   { throw "找不到 NPS Browser 主程序: $Exe（用于加载反序列化所需的类型）" }

Add-Type -AssemblyName System.Runtime.Serialization
[void][Reflection.Assembly]::LoadFrom($Exe)

$fs = [IO.File]::OpenRead($Cache)
$bf = New-Object System.Runtime.Serialization.Formatters.Binary.BinaryFormatter
$obj = $bf.Deserialize($fs)
$fs.Close()

$sw = New-Object System.IO.StreamWriter($Out, $false, (New-Object System.Text.UTF8Encoding($false)))
$sw.WriteLine("TitleId`tContentId`tTitleName`tcontentType`tIsDLC`tIsUpdate`tIsTheme`tIsAvatar`tIsCompPack`tItsPsx`tItsPsp`tItsPS3`tpkg")

function Clean-Text([string]$s) {
  if ($null -eq $s) { return '' }
  return ($s -replace "[`t`r`n]", ' ')
}

$n = 0
foreach ($it in $obj.localDatabase) {
  $sw.WriteLine(("{0}`t{1}`t{2}`t{3}`t{4}`t{5}`t{6}`t{7}`t{8}`t{9}`t{10}`t{11}`t{12}" -f `
    (Clean-Text $it.TitleId), (Clean-Text $it.ContentId), (Clean-Text $it.TitleName), (Clean-Text $it.contentType), `
    $it.IsDLC, $it.IsUpdate, $it.IsTheme, $it.IsAvatar, $it.ItsCompPack, $it.ItsPsx, $it.ItsPsp, $it.ItsPS3, (Clean-Text $it.pkg)))
  $n++
  if ($it.DlcItm) {
    foreach ($d in $it.DlcItm) {
      $sw.WriteLine(("{0}`t{1}`t{2}`t{3}`t{4}`t{5}`t{6}`t{7}`t{8}`t{9}`t{10}`t{11}`t{12}" -f `
        (Clean-Text $d.TitleId), (Clean-Text $d.ContentId), (Clean-Text $d.TitleName), (Clean-Text $d.contentType), `
        $d.IsDLC, $d.IsUpdate, $d.IsTheme, $d.IsAvatar, $d.ItsCompPack, $d.ItsPsx, $d.ItsPsp, $d.ItsPS3, (Clean-Text $d.pkg)))
      $n++
    }
  }
}
$sw.Close()
Write-Output ("导出行数: " + $n + " -> " + $Out)
