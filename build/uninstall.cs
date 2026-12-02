// RuleForge uninstaller: stops the app, removes shortcuts / registry / program
// files, and optionally the logs and caches.  Compiled with csc 4.8 (C# 5).
using System;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

internal static class Program
{
    private const string AppName = "RuleForge";
    private const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\RuleForge";
    private const string AppKey = @"Software\RuleForge";

    [STAThread]
    private static int Main(string[] args)
    {
        bool silent = HasFlag(args, "/S");
        bool purge = HasFlag(args, "/purge");
        if (HasFlag(args, "/keepdata")) purge = false;
        string installDir = ValueOf(args, "/dir");
        bool secondPass = !string.IsNullOrEmpty(installDir);

        if (secondPass)
        {
            installDir = installDir.TrimEnd('\\');
            Thread.Sleep(900);
            DeleteTree(installDir);
            StartSelfCleanup();
            return 0;
        }

        installDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        if (!EnsureStopped(silent)) return 1;

        if (!silent)
        {
            if (!Confirm("卸载 " + AppName, "确定要卸载 " + AppName + " 吗？")) return 0;
            purge = Confirm("删除全部组件",
                "你想要完全删除 RuleForge 所有组件吗？\r\n\r\n"
                + "是：连日志与缓存一起删除（%APPDATA%\\RuleForge、%LOCALAPPDATA%\\RuleForge）\r\n"
                + "否：保留日志与缓存，只删程序、快捷方式和注册表");
        }

        RemoveShortcuts();
        RemoveRegistry();

        string temp = Path.Combine(Path.GetTempPath(), "RuleForge-uninstall-" + Process.GetCurrentProcess().Id + ".exe");
        try
        {
            File.Copy(Application.ExecutablePath, temp, true);
            string arguments = "/S /dir \"" + installDir + "\"" + (purge ? " /purge" : " /keepdata");
            ProcessStartInfo info = new ProcessStartInfo(temp, arguments);
            info.UseShellExecute = false;
            info.CreateNoWindow = true;
            Process.Start(info);
            return 0;
        }
        catch (Exception ex)
        {
            // fall back to deleting in-process (the exe file itself will stay)
            if (purge) RemoveData();
            DeleteTree(installDir);
            if (!silent)
            {
                MessageBox.Show("卸载过程中出现问题：\r\n" + ex.Message + "\r\n\r\n"
                    + "请手动删除目录：" + installDir, AppName,
                    MessageBoxButtons.OK, MessageBoxIcon.Warning);
            }
            return 1;
        }
    }

    // ------------------------------------------------------------------ helpers

    private static bool HasFlag(string[] args, string flag)
    {
        foreach (string arg in args)
        {
            if (string.Equals(arg, flag, StringComparison.OrdinalIgnoreCase)) return true;
        }
        return false;
    }

    private static string ValueOf(string[] args, string flag)
    {
        for (int i = 0; i < args.Length; i++)
        {
            if (string.Equals(args[i], flag, StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
            {
                return args[i + 1];
            }
        }
        return "";
    }

    private static bool Confirm(string title, string message)
    {
        DialogResult result = MessageBox.Show(message, AppName + " — " + title,
            MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button1);
        return result == DialogResult.Yes;
    }

    private static bool EnsureStopped(bool silent)
    {
        string[] names = new string[] { AppName, "rfserver" };
        bool running = false;
        foreach (string name in names)
        {
            Process[] found = Process.GetProcessesByName(name);
            if (found.Length > 0) running = true;
        }
        if (!running) return true;

        if (!silent)
        {
            DialogResult answer = MessageBox.Show(
                AppName + " 正在运行，需要先关闭它才能卸载。\r\n\r\n是否现在结束这些进程？",
                AppName + " — 正在运行", MessageBoxButtons.YesNo, MessageBoxIcon.Warning,
                MessageBoxDefaultButton.Button1);
            if (answer != DialogResult.Yes) return false;
        }

        foreach (string name in names)
        {
            foreach (Process process in Process.GetProcessesByName(name))
            {
                try
                {
                    process.Kill();
                    process.WaitForExit(4000);
                }
                catch (Exception) { }
            }
        }
        Thread.Sleep(600);
        return true;
    }

    private static void RemoveShortcuts()
    {
        string[] folders = new string[]
        {
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), AppName),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonPrograms), AppName),
        };
        foreach (string folder in folders) DeleteTree(folder);

        string[] shortcuts = new string[]
        {
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), AppName + ".lnk"),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonDesktopDirectory), AppName + ".lnk"),
        };
        foreach (string file in shortcuts) TryDeleteFile(file);
    }

    private static void RemoveRegistry()
    {
        TryDeleteKey(Registry.CurrentUser, UninstallKey);
        TryDeleteKey(Registry.CurrentUser, AppKey);

        TryDeleteKey(Registry.LocalMachine, UninstallKey, RegistryView.Registry64);
        TryDeleteKey(Registry.LocalMachine, UninstallKey, RegistryView.Registry32);
        TryDeleteKey(Registry.LocalMachine, AppKey, RegistryView.Registry64);
        TryDeleteKey(Registry.LocalMachine, AppKey, RegistryView.Registry32);
    }

    private static void TryDeleteKey(RegistryKey root, string path)
    {
        try
        {
            root.DeleteSubKeyTree(path, false);
        }
        catch (Exception) { }
    }

    private static void TryDeleteKey(RegistryKey root, string path, RegistryView view)
    {
        try
        {
            using (RegistryKey Base = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, view))
            {
                Base.DeleteSubKeyTree(path, false);
            }
        }
        catch (Exception) { }
    }

    private static void RemoveData()
    {
        string[] folders = new string[]
        {
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), AppName),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), AppName),
        };
        foreach (string folder in folders) DeleteTree(folder);
    }

    private static void DeleteTree(string folder)
    {
        if (string.IsNullOrEmpty(folder) || !Directory.Exists(folder)) return;
        for (int attempt = 0; attempt < 10; attempt++)
        {
            try
            {
                ClearReadOnly(folder);
                Directory.Delete(folder, true);
                return;
            }
            catch (Exception)
            {
                Thread.Sleep(300);
            }
        }
    }

    private static void ClearReadOnly(string folder)
    {
        try
        {
            foreach (string file in Directory.GetFiles(folder, "*", SearchOption.AllDirectories))
            {
                FileAttributes attributes = File.GetAttributes(file);
                if ((attributes & FileAttributes.ReadOnly) == FileAttributes.ReadOnly)
                {
                    File.SetAttributes(file, attributes & ~FileAttributes.ReadOnly);
                }
            }
        }
        catch (Exception) { }
    }

    private static void TryDeleteFile(string path)
    {
        try
        {
            if (File.Exists(path)) File.Delete(path);
        }
        catch (Exception) { }
    }

    private static void StartSelfCleanup()
    {
        try
        {
            string self = Application.ExecutablePath;
            string script = "/c ping 127.0.0.1 -n 3 > nul & del /f /q \"" + self + "\"";
            ProcessStartInfo info = new ProcessStartInfo("cmd.exe", script);
            info.UseShellExecute = false;
            info.CreateNoWindow = true;
            Process.Start(info);
        }
        catch (Exception) { }
    }
}
