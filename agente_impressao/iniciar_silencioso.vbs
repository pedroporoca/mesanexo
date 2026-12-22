Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
pasta = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = pasta
shell.Run "pythonw.exe """ & pasta & "\agente.py"" --silencioso", 0, False
