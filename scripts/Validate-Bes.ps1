<#
.SYNOPSIS
    Validate BigFix BES XML files (.bes) against BES.xsd with the .NET XmlReader. No dependencies.

.DESCRIPTION
    Schema validation only (validate_bes.py adds lint checks). Prints one line per file plus any
    validation messages with line:column, then a summary. Exit code: 0 = all valid, 1 = a file
    failed, 2 = schema could not be loaded or nothing matched.

.PARAMETER Path
    One or more .bes files or directories (directories are searched recursively for *.bes).

.PARAMETER SchemaPath
    Path to BES.xsd. Defaults to ..\schemas\BES.xsd relative to this script.

.PARAMETER PassThru
    Also return a result object per file (Path, IsValid, Messages).

.EXAMPLE
    pwsh -File scripts/Validate-Bes.ps1 examples

.EXAMPLE
    pwsh -File scripts/Validate-Bes.ps1 -Path .\MyFixlet.bes -SchemaPath C:\schemas\BES.xsd
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0, ValueFromRemainingArguments)]
    [string[]] $Path,

    [string] $SchemaPath = (Join-Path $PSScriptRoot '..\schemas\BES.xsd'),

    [switch] $PassThru
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath $SchemaPath)) {
    Write-Error "Schema not found: $SchemaPath"
    exit 2
}
$SchemaPath = (Resolve-Path -LiteralPath $SchemaPath).Path

$files = foreach ($p in $Path) {
    if (Test-Path -LiteralPath $p -PathType Container) {
        Get-ChildItem -LiteralPath $p -Recurse -Filter *.bes -File | Sort-Object FullName
    }
    elseif (Test-Path -LiteralPath $p -PathType Leaf) {
        Get-Item -LiteralPath $p
    }
    else {
        Get-Item -Path $p -ErrorAction SilentlyContinue
    }
}
$files = @($files | Where-Object { $_ } | Sort-Object FullName -Unique)
if ($files.Count -eq 0) {
    Write-Error 'Nothing to validate.'
    exit 2
}

$schemaSet = [System.Xml.Schema.XmlSchemaSet]::new()
try {
    # BES.xsd declares no targetNamespace, so it is registered under the null namespace.
    [void] $schemaSet.Add($null, $SchemaPath)
    $schemaSet.Compile()
}
catch {
    Write-Error "Cannot load schema ${SchemaPath}: $($_.Exception.Message)"
    exit 2
}

$results = foreach ($file in $files) {
    $messages = [System.Collections.Generic.List[string]]::new()
    $settings = [System.Xml.XmlReaderSettings]::new()
    $settings.ValidationType = [System.Xml.ValidationType]::Schema
    $settings.ValidationFlags = $settings.ValidationFlags -bor [System.Xml.Schema.XmlSchemaValidationFlags]::ReportValidationWarnings
    $settings.Schemas.Add($schemaSet) | Out-Null
    $settings.DtdProcessing = [System.Xml.DtdProcessing]::Prohibit   # .bes files are untrusted input
    $settings.XmlResolver = $null                                     # never fetch external resources
    $handler = [System.Xml.Schema.ValidationEventHandler] {
        param($sender, $e)
        $messages.Add(('{0} line {1}:{2}: {3}' -f $e.Severity, $e.Exception.LineNumber, $e.Exception.LinePosition, $e.Message))
    }
    $settings.add_ValidationEventHandler($handler)

    $reader = $null
    try {
        $reader = [System.Xml.XmlReader]::Create($file.FullName, $settings)
        while ($reader.Read()) { }
    }
    catch {
        $messages.Add("Error: $($_.Exception.Message)")
    }
    finally {
        if ($reader) { $reader.Dispose() }
    }

    [pscustomobject]@{
        Path     = $file.FullName
        IsValid  = -not @($messages | Where-Object { $_ -like 'Error*' }).Count
        Messages = $messages.ToArray()
    }
}

$failed = 0
foreach ($r in $results) {
    if (-not $r.IsValid) { $failed++ }
    Write-Host ("{0} {1}" -f ($(if ($r.IsValid) { 'OK  ' } else { 'FAIL' })), $r.Path)
    foreach ($m in $r.Messages) { Write-Host "    $m" }
}
Write-Host ('{0}/{1} file(s) valid against {2}' -f (@($results).Count - $failed), @($results).Count, (Split-Path $SchemaPath -Leaf))

if ($PassThru) { $results }
exit $(if ($failed) { 1 } else { 0 })
