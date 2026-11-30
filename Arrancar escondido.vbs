' Arranca Cartel Express sin ventana (en segundo plano)
Set fso = CreateObject("Scripting.FileSystemObject")
carpeta = fso.GetParentFolderName(WScript.ScriptFullName)
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = carpeta
sh.Run "cmd /c """ & carpeta & "\Arrancar Cartel Express.bat""", 0, False
