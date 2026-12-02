Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

projectDir = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = projectDir & "\venv\Scripts\pythonw.exe"
appScript = projectDir & "\app.py"

If Not fso.FileExists(pythonw) Then
    MsgBox "Ambiente virtual (venv) nao encontrado." & vbCrLf & _
           "Execute o arquivo instalar.bat primeiro neste computador.", _
           vbExclamation, "Central de Midia"
    WScript.Quit 1
End If

shell.CurrentDirectory = projectDir
shell.Run """" & pythonw & """ """ & appScript & """", 0, False