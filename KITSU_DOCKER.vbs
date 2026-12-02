Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
dockDir = fso.GetParentFolderName(WScript.ScriptFullName)
kpmPy = fso.BuildPath(dockDir, "..\KITSU-PROJECT-manager\KPM 1.0\Python313\pythonw.exe")
mainPy = fso.BuildPath(dockDir, "main.py")

If fso.FileExists(kpmPy) Then
    shell.Run """" & kpmPy & """ """ & mainPy & """", 0, False
Else
    shell.Run "pythonw """ & mainPy & """", 0, False
End If
