# Input normalization shared by CLI V3 guards. This file is a library, not a hook.
function ConvertTo-KiroHookEvent {
    param($EventObject)
    $inp = $EventObject.tool_input
    if (-not $inp) { return $EventObject }
    $ops = if ($inp.ops) { @($inp.ops) } else { @($inp) }
    foreach ($op in $ops) {
        if (-not $op.path -and $op.file_path) { $op | Add-Member -NotePropertyName path -NotePropertyValue $op.file_path -Force }
        $candidate = $op.content
        if ($null -eq $candidate) { $candidate = $op.text }
        if ($null -eq $candidate) { $candidate = $op.newStr }
        if ($null -eq $candidate) { $candidate = $op.new_str }
        if ($op.path -and $null -ne $candidate) {
            $target = $op.path
            if (-not [IO.Path]::IsPathRooted($target) -and $EventObject.cwd) {
                $target = Join-Path $EventObject.cwd $target
            }
            if (Test-Path -LiteralPath $target -PathType Leaf) {
                $before = [IO.File]::ReadAllText($target)
                if ($EventObject.tool_name -eq 'fs_append') { $candidate = $before + $candidate }
                elseif ($EventObject.tool_name -eq 'str_replace') {
                    $old = $op.oldStr
                    if ($null -eq $old) { $old = $op.old_str }
                    if (-not [string]::IsNullOrEmpty($old)) { $candidate = $before.Replace($old, $candidate) }
                }
            }
            $op | Add-Member -NotePropertyName content -NotePropertyValue $candidate -Force
        }
    }
    $inp | Add-Member -NotePropertyName ops -NotePropertyValue $ops -Force
    return $EventObject
}
