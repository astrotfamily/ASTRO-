Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = scriptDir & "\venv\Scripts\pythonw.exe"
appPy = scriptDir & "\astro_app.py"
WshShell.CurrentDirectory = scriptDir
CreateObject("Shell.Application").ShellExecute pythonw, """" & appPy & """", scriptDir, "open", 0