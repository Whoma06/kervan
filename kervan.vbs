' Kervan'i hic pencere acmadan baslatir (kervan.ps1'i gizli calistirir).
Set sh = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
d = fs.GetParentFolderName(WScript.ScriptFullName)
hl = sh.ExpandEnvironmentStrings("%SystemRoot%") & "\System32\conhost.exe"
ps = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & d & "\" & WScript.Arguments(0) & """"
If fs.FileExists(hl) Then ps = """" & hl & """ --headless " & ps
sh.Run ps, 0, False
