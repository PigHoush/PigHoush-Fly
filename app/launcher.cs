// PigHoush Fly - native launcher (compiled by build-exe.bat with Windows' own csc.exe)
//
// Why a C# launcher instead of PyInstaller:
//   * PyInstaller would embed PySide6 (~60-80 MB), have to be rebuilt on every code
//     change, and frequently trips antivirus. This exe is ~15 KB and the real code
//     keeps living in app\*.py, so edits take effect on the next start.
//   * Built with the csc.exe that ships inside .NET Framework 4.x, so there is no
//     toolchain to download and nothing extra to keep in the repo.
//
// Behaviour (mirrors launch.vbs):
//   * no console window ever appears (/target:winexe + CreateNoWindow)
//   * interpreter path comes from config.json "python", falling back to
//     runtime\python\pythonw.exe
//   * elevation is requested ONLY when config.json has "tun": true
//   * extra command line arguments are forwarded to app\main.pyw
//     (e.g. "PigHoush Fly.exe" --version  -> writes runtime\version.txt)
//
// Keep this file pure ASCII: it is compiled with the default code page.

using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Text;
using System.Text.RegularExpressions;

internal static class Program
{
    private const uint MB_ICONERROR = 0x00000010;
    private const int ERROR_CANCELLED = 1223;

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int MessageBoxW(IntPtr hWnd, string text, string caption, uint type);

    private static string Root
    {
        get
        {
            // EntryAssembly, not Application.ExecutablePath: avoids a WinForms reference.
            Assembly asm = Assembly.GetEntryAssembly();
            string path = asm != null ? asm.Location : Process.GetCurrentProcess().MainModule.FileName;
            return Path.GetDirectoryName(path);
        }
    }

    private static string Grab(string text, string pattern)
    {
        if (string.IsNullOrEmpty(text)) return string.Empty;
        Match m = Regex.Match(text, pattern, RegexOptions.IgnoreCase);
        return m.Success && m.Groups.Count > 1 ? m.Groups[1].Value : string.Empty;
    }

    private static string Quote(string s)
    {
        return "\"" + s.Replace("\"", "\\\"") + "\"";
    }

    private static bool IsAdmin()
    {
        try
        {
            using (WindowsIdentity id = WindowsIdentity.GetCurrent())
                return new WindowsPrincipal(id).IsInRole(WindowsBuiltInRole.Administrator);
        }
        catch
        {
            return false;
        }
    }

    [STAThread]
    private static int Main(string[] args)
    {
        string root = Root;
        string cfgPath = Path.Combine(root, "config.json");
        string scriptPath = Path.Combine(root, "app", "main.pyw");

        if (!File.Exists(scriptPath))
        {
            MessageBoxW(IntPtr.Zero, "Cannot find app\\main.pyw under:\n" + root,
                        "PigHoush Fly", MB_ICONERROR);
            return 1;
        }

        string cfg = string.Empty;
        try
        {
            if (File.Exists(cfgPath)) cfg = File.ReadAllText(cfgPath, Encoding.UTF8);
        }
        catch
        {
            // unreadable config: fall through with defaults
        }

        // config.json stores the path JSON-escaped ("runtime\\python\\pythonw.exe")
        string pyRel = Grab(cfg, "\"python\"\\s*:\\s*\"([^\"]+)\"").Replace("\\\\", "\\");
        string script = Quote(scriptPath);
        string extra = string.Empty;
        if (args != null && args.Length > 0)
        {
            StringBuilder sb = new StringBuilder();
            foreach (string a in args) sb.Append(' ').Append(Quote(a));
            extra = sb.ToString();
        }
        string arguments = script + extra;

        string py = string.Empty;
        if (!string.IsNullOrEmpty(pyRel))
            py = pyRel.StartsWith("\\") ? pyRel : Path.Combine(root, pyRel);
        if (string.IsNullOrEmpty(py) || !File.Exists(py))
            py = Path.Combine(root, "runtime", "python", "pythonw.exe");

        if (!File.Exists(py))
        {
            MessageBoxW(IntPtr.Zero,
                        "Python interpreter not found:\n" + py + "\n\n" +
                        "Restore runtime\\python or fix the 'python' value in config.json.",
                        "PigHoush Fly", MB_ICONERROR);
            return 1;
        }

        bool needAdmin = Grab(cfg, "\"tun\"\\s*:\\s*(true|false)")
                         .ToLowerInvariant() == "true";

        try
        {
            if (needAdmin && !IsAdmin())
            {
                // TUN needs elevation. One UAC prompt, still no console window.
                ProcessStartInfo elev = new ProcessStartInfo(py, arguments)
                {
                    WorkingDirectory = root,
                    UseShellExecute = true,
                    Verb = "runas",
                    WindowStyle = ProcessWindowStyle.Hidden
                };
                Process.Start(elev);
            }
            else
            {
                ProcessStartInfo psi = new ProcessStartInfo(py, arguments)
                {
                    WorkingDirectory = root,
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    WindowStyle = ProcessWindowStyle.Hidden
                };
                Process.Start(psi);
            }
        }
        catch (System.ComponentModel.Win32Exception ex)
        {
            if (ex.NativeErrorCode == ERROR_CANCELLED) return 0;   // user declined UAC
            MessageBoxW(IntPtr.Zero, "Failed to start PigHoush Fly:\n" + ex.Message,
                        "PigHoush Fly", MB_ICONERROR);
            return 1;
        }
        catch (Exception ex)
        {
            MessageBoxW(IntPtr.Zero, "Failed to start PigHoush Fly:\n" + ex.Message,
                        "PigHoush Fly", MB_ICONERROR);
            return 1;
        }

        return 0;
    }
}