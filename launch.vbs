' PigHoush Fly - silent launcher
'
' Runs the GUI with pythonw.exe so no console window ever appears.
' Elevation is requested ONLY when config.json says "tun": true,
' because building the TUN adapter is the one thing that needs admin.
' With tun off, the app starts as a normal user with no UAC prompt.
'
' Usage:
'   wscript launch.vbs                  start normally (no console, no console flash)
'   wscript launch.vbs --version        extra args are passed through to app\main.pyw
'   cscript //nologo launch.vbs check   self-check only, writes runtime\launch_check.txt
'
' Interpreter root comes from config.json "python" (same rule as the rest of the app),
' falling back to runtime\python\pythonw.exe.

Option Explicit

Dim fso, sh, shellApp
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
Set shellApp = CreateObject("Shell.Application")

Dim root, cfgPath, scriptPath, reportPath, q
root = fso.GetParentFolderName(WScript.ScriptFullName)
cfgPath = fso.BuildPath(root, "config.json")
scriptPath = fso.BuildPath(root, "app\main.pyw")
reportPath = fso.BuildPath(root, "runtime\launch_check.txt")
q = Chr(34)

' ---------- helpers ----------
Function ReadAll(p)
    Dim f
    ReadAll = ""
    If Not fso.FileExists(p) Then Exit Function
    On Error Resume Next
    Set f = fso.OpenTextFile(p, 1, False, 0)
    If Err.Number = 0 Then
        ReadAll = f.ReadAll
        f.Close
    End If
    Err.Clear
    On Error GoTo 0
End Function

Function Grab(pattern, text)
    Dim re, m
    Grab = ""
    If text = "" Then Exit Function
    On Error Resume Next
    Set re = New RegExp
    re.Pattern = pattern
    re.IgnoreCase = True
    re.Global = False
    Set m = re.Execute(text)
    If Err.Number = 0 Then
        If m.Count > 0 Then Grab = m(0).SubMatches(0)
    End If
    Err.Clear
    On Error GoTo 0
End Function

Function IsAdmin()
    Dim rc
    IsAdmin = False
    On Error Resume Next
    rc = sh.Run(sh.ExpandEnvironmentStrings("%COMSPEC%") & " /c net session >nul 2>&1", 0, True)
    If Err.Number = 0 Then IsAdmin = (rc = 0)
    Err.Clear
    On Error GoTo 0
End Function

Function Quote(s)
    Quote = Chr(34) & s & Chr(34)
End Function

' ---------- read config ----------
Dim rawCfg, pyRel, pyExe, tunStr, needAdmin, adminNow, checkOnly, extraArgs
rawCfg = ReadAll(cfgPath)
pyRel = Grab(q & "python" & q & "\s*:\s*" & q & "([^" & q & "]+)" & q, rawCfg)
' config.json stores the path JSON-escaped ("runtime\\python\\pythonw.exe");
' collapse the doubled separators so FileExists and Popen see a clean path.
pyRel = Replace(pyRel, "\\", "\")
tunStr = Grab(q & "tun" & q & "\s*:\s*(true|false)", rawCfg)
needAdmin = (LCase(tunStr) = "true")

' ---------- resolve interpreter ----------
pyExe = ""
If pyRel <> "" Then
    If Left(pyRel, 1) = "\" Then
        pyExe = pyRel
    Else
        pyExe = fso.BuildPath(root, pyRel)
    End If
End If
If pyExe = "" Then pyExe = fso.BuildPath(root, "runtime\python\pythonw.exe")
If Not fso.FileExists(pyExe) Then pyExe = fso.BuildPath(root, "runtime\python\pythonw.exe")

' ---------- args ----------
checkOnly = False
extraArgs = ""
Dim i, a
For i = 0 To WScript.Arguments.Count - 1
    a = WScript.Arguments(i)
    If LCase(a) = "check" And i = 0 Then
        checkOnly = True
    Else
        extraArgs = extraArgs & " " & Quote(a)
    End If
Next

' ---------- self check ----------
If checkOnly Then
    Dim lines
    lines = Array( _
        "root=" & root, _
        "config=" & cfgPath & " exists=" & fso.FileExists(cfgPath), _
        "python_from_config=" & pyRel, _
        "python_exe=" & pyExe & " exists=" & fso.FileExists(pyExe), _
        "script=" & scriptPath & " exists=" & fso.FileExists(scriptPath), _
        "tun=" & LCase(tunStr), _
        "need_admin=" & needAdmin, _
        "is_admin_now=" & IsAdmin(), _
        "args=" & extraArgs)
    Dim f2, t, consoleHost
    ' cscript has a console; under wscript each Echo pops a dialog box,
    ' so only the report file is written there. Keep this file pure ASCII:
    ' cscript reads .vbs as ANSI, and non-ASCII bytes here swallow code.
    consoleHost = (InStr(LCase(WScript.FullName), "cscript") > 0)
    For Each t In lines
        If consoleHost Then WScript.Echo t
    Next
    On Error Resume Next
    Dim rf
    Set rf = fso.CreateTextFile(reportPath, True, True)
    If Err.Number = 0 Then
        rf.WriteLine Join(lines, vbCrLf)
        rf.Close
    End If
    Err.Clear
    On Error GoTo 0
    WScript.Quit 0
End If

' ---------- launch ----------
If Not fso.FileExists(scriptPath) Then
    MsgBox "Cannot find app\main.pyw under:" & vbCrLf & root, 16, "PigHoush Fly"
    WScript.Quit 1
End If
If Not fso.FileExists(pyExe) Then
    MsgBox "Python interpreter not found:" & vbCrLf & pyExe & vbCrLf & vbCrLf & _
           "Restore runtime\python or fix the 'python' value in config.json.", 16, "PigHoush Fly"
    WScript.Quit 1
End If

adminNow = IsAdmin()

If needAdmin And Not adminNow Then
    ' TUN needs elevation: ask once via UAC, still with no console window.
    On Error Resume Next
    shellApp.ShellExecute pyExe, Quote(scriptPath) & extraArgs, root, "runas", 1
    If Err.Number <> 0 Then
        MsgBox "Elevation was cancelled or failed." & vbCrLf & Err.Description, 16, "PigHoush Fly"
        Err.Clear
    End If
    On Error GoTo 0
Else
    sh.CurrentDirectory = root
    On Error Resume Next
    sh.Run Quote(pyExe) & " " & Quote(scriptPath) & extraArgs, 0, False
    If Err.Number <> 0 Then
        MsgBox "Failed to start PigHoush Fly:" & vbCrLf & Err.Description, 16, "PigHoush Fly"
        Err.Clear
    End If
    On Error GoTo 0
End If

WScript.Quit 0