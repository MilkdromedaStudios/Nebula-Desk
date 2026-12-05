Set shell = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
root = fs.GetParentFolderName(WScript.ScriptFullName)
python = root & "\.venv\Scripts\pythonw.exe"
If fs.FileExists(python) Then
  shell.CurrentDirectory = root
  shell.Run Chr(34) & python & Chr(34) & " " & Chr(34) & root & "\main.py" & Chr(34), 0, False
Else
  MsgBox "Run setup.bat once to install Nebula Desk.", 64, "Nebula Desk"
End If
