Option Explicit
Dim fs, sh, root, answer, cmd
Set fs = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
root = fs.GetParentFolderName(fs.GetParentFolderName(WScript.ScriptFullName))
answer = MsgBox("Start with a visible console?" & vbCrLf & "Yes = console; No = hidden (logs saved); Cancel = exit.", vbYesNoCancel + vbQuestion, "Stat_obr Research Lab")
If answer = vbCancel Then WScript.Quit
sh.CurrentDirectory = root
If answer = vbYes Then
  sh.Run "cmd.exe /d /s /c " & Chr(34) & Chr(34) & root & "\run_windows.bat" & Chr(34) & Chr(34), 1, False
Else
  sh.Run "cmd.exe /d /s /c " & Chr(34) & Chr(34) & root & "\scripts\run_hidden_windows.bat" & Chr(34) & Chr(34), 0, False
End If
