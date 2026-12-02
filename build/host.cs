// RuleForge native host: a plain WinForms window with an embedded WebView2.
// It starts the bundled Python server on a loopback port and shows the UI,
// so the app never borrows an Edge window and never shows a URL bar.
//
// Compiled with the .NET Framework 4.8 csc.exe (C# 5): avoid newer syntax.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;


internal static class JobKeeper
{
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr CreateJobObject(IntPtr attributes, string name);

    [DllImport("kernel32.dll")]
    private static extern bool SetInformationJobObject(IntPtr job, int infoClass, IntPtr info, uint length);

    [DllImport("kernel32.dll")]
    private static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);

    [StructLayout(LayoutKind.Sequential)]
    private struct JOBOBJECT_BASIC_LIMIT_INFORMATION
    {
        public long PerProcessUserTimeLimit;
        public long PerJobUserTimeLimit;
        public uint LimitFlags;
        public UIntPtr MinimumWorkingSetSize;
        public UIntPtr MaximumWorkingSetSize;
        public uint ActiveProcessLimit;
        public UIntPtr Affinity;
        public uint PriorityClass;
        public uint SchedulingClass;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct IO_COUNTERS
    {
        public ulong ReadOperationCount;
        public ulong WriteOperationCount;
        public ulong OtherOperationCount;
        public ulong ReadTransferCount;
        public ulong WriteTransferCount;
        public ulong OtherTransferCount;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    {
        public JOBOBJECT_BASIC_LIMIT_INFORMATION BasicLimitInformation;
        public IO_COUNTERS IoInfo;
        public UIntPtr ProcessMemoryLimit;
        public UIntPtr JobMemoryLimit;
        public UIntPtr PeakProcessMemoryUsed;
        public UIntPtr PeakJobMemoryUsed;
    }

    private const int JobObjectExtendedLimitInformation = 9;
    private const uint JobObjectLimitKillOnJobClose = 0x2000;

    private static IntPtr job = IntPtr.Zero;

    public static void Attach(Process process)
    {
        try
        {
            if (job == IntPtr.Zero)
            {
                job = CreateJobObject(IntPtr.Zero, null);
                if (job == IntPtr.Zero) return;
                JOBOBJECT_EXTENDED_LIMIT_INFORMATION info = new JOBOBJECT_EXTENDED_LIMIT_INFORMATION();
                info.BasicLimitInformation.LimitFlags = JobObjectLimitKillOnJobClose;
                int size = Marshal.SizeOf(typeof(JOBOBJECT_EXTENDED_LIMIT_INFORMATION));
                IntPtr buffer = Marshal.AllocHGlobal(size);
                try
                {
                    Marshal.StructureToPtr(info, buffer, false);
                    SetInformationJobObject(job, JobObjectExtendedLimitInformation, buffer, (uint)size);
                }
                finally
                {
                    Marshal.FreeHGlobal(buffer);
                }
            }
            AssignProcessToJobObject(job, process.Handle);
        }
        catch (Exception) { }
    }
}


internal static class TitleBar
{
    [System.Runtime.InteropServices.DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);

    private const int UseImmersiveDarkModeOld = 19;
    private const int UseImmersiveDarkMode = 20;

    public static bool SystemPrefersDark()
    {
        try
        {
            using (Microsoft.Win32.RegistryKey key = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(
                @"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"))
            {
                if (key != null)
                {
                    object value = key.GetValue("AppsUseLightTheme");
                    if (value is int) return (int)value == 0;
                }
            }
        }
        catch (Exception) { }
        return true; // our UI is dark, so default to dark
    }

    public static void Apply(Form form)
    {
        try
        {
            int dark = SystemPrefersDark() ? 1 : 0;
            int size = sizeof(int);
            if (DwmSetWindowAttribute(form.Handle, UseImmersiveDarkMode, ref dark, size) != 0)
            {
                DwmSetWindowAttribute(form.Handle, UseImmersiveDarkModeOld, ref dark, size);
            }
        }
        catch (Exception) { }
    }
}


internal static class Program
{
    private const string AppName = "RuleForge";
    private const string AppVersion = "2.7.4";

    private static Process server;
    private static string baseDir;
    private static string dataDir;

    [STAThread]
    private static int Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);

        baseDir = AppDomain.CurrentDomain.BaseDirectory;
        dataDir = ResolveDataDir();

        int port = FreePort();
        if (port <= 0)
        {
            ShowError("无法分配本地端口。");
            return 1;
        }

        string serverExe = Path.Combine(baseDir, "app", "rfserver.exe");
        if (!File.Exists(serverExe))
        {
            ShowError("找不到 app\\rfserver.exe，请重新安装 " + AppName + "。");
            return 1;
        }

        try
        {
            ProcessStartInfo info = new ProcessStartInfo(serverExe, "--serve --port " + port);
            info.WorkingDirectory = Path.Combine(baseDir, "app");
            info.UseShellExecute = false;
            info.CreateNoWindow = true;
            info.WindowStyle = ProcessWindowStyle.Hidden;
            server = Process.Start(info);
            if (server != null) JobKeeper.Attach(server);
        }
        catch (Exception ex)
        {
            ShowError("启动本地服务失败：\r\n" + ex.Message);
            return 1;
        }

        AppDomain.CurrentDomain.ProcessExit += delegate { StopServer(); };

        if (!WaitForHealth(port, 25000))
        {
            StopServer();
            ShowError("本地服务启动超时。\r\n\r\n日志目录：" + Path.Combine(dataDir, "logs"));
            return 1;
        }

        string url = "http://127.0.0.1:" + port + "/";

        Form form = new Form();
        form.Text = string.Empty; // no caption text; the app UI already shows the name
        form.Width = 1280;
        form.Height = 880;
        form.MinimumSize = new Size(980, 640);
        form.StartPosition = FormStartPosition.CenterScreen;
        form.BackColor = Color.FromArgb(13, 17, 23);
        form.Icon = LoadIcon();
        form.ShowIcon = false; // no icon in the caption; the exe icon is used by the taskbar

        WebView2 web = new WebView2();
        web.Dock = DockStyle.Fill;
        web.DefaultBackgroundColor = Color.FromArgb(13, 17, 23);
        form.Controls.Add(web);

        form.FormClosing += delegate { StopServer(); };
        form.Load += delegate { TitleBar.Apply(form); };
        form.Activated += delegate { TitleBar.Apply(form); };

        form.Load += async delegate
        {
            try
            {
                string profile = Path.Combine(dataDir, "WebView2");
                Directory.CreateDirectory(profile);
                CoreWebView2Environment env = await CoreWebView2Environment.CreateAsync(null, profile);
                await web.EnsureCoreWebView2Async(env);
                CoreWebView2 core = web.CoreWebView2;
                core.Settings.AreDefaultContextMenusEnabled = false;
                core.Settings.AreDevToolsEnabled = false;
                core.Settings.IsStatusBarEnabled = false;
                core.Settings.AreBrowserAcceleratorKeysEnabled = false;
                core.PermissionRequested += delegate(object sender, CoreWebView2PermissionRequestedEventArgs e)
                {
                    // the paste dialog reads the clipboard on purpose; don't nag the user
                    if (e.PermissionKind == CoreWebView2PermissionKind.ClipboardRead)
                    {
                        e.State = CoreWebView2PermissionState.Allow;
                    }
                };
                core.DownloadStarting += OnDownloadStarting;
                core.NewWindowRequested += delegate(object sender, CoreWebView2NewWindowRequestedEventArgs e)
                {
                    e.Handled = true;
                };
                core.Navigate(url);
            }
            catch (Exception ex)
            {
                ShowError("无法初始化 WebView2 运行时。\r\n\r\n请确认已安装 Microsoft Edge WebView2 Runtime。\r\n\r\n"
                          + ex.Message);
                form.Close();
            }
        };

        Application.Run(form);
        StopServer();
        return 0;
    }

    private static void OnDownloadStarting(object sender, CoreWebView2DownloadStartingEventArgs e)
    {
        try
        {
            string suggested = Path.GetFileName(e.ResultFilePath);
            if (string.IsNullOrEmpty(suggested)) suggested = "ruleforge-export.txt";
            SaveFileDialog dialog = new SaveFileDialog();
            dialog.Title = "保存导出文件";
            dialog.FileName = suggested;
            dialog.Filter = "所有文件 (*.*)|*.*";
            dialog.InitialDirectory = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            dialog.OverwritePrompt = true;
            if (dialog.ShowDialog() == DialogResult.OK)
            {
                e.ResultFilePath = dialog.FileName;
                e.Handled = true;
            }
            else
            {
                e.Cancel = true;
                e.Handled = true;
            }
        }
        catch (Exception)
        {
            // fall back to the runtime's own download handling
        }
    }

    private static Icon LoadIcon()
    {
        try
        {
            string path = Path.Combine(baseDir, "assets", "ruleforge.ico");
            if (File.Exists(path)) return new Icon(path);
        }
        catch (Exception) { }
        return null;
    }

    private static string ResolveDataDir()
    {
        string[] candidates = new string[]
        {
            Environment.GetEnvironmentVariable("RULEFORGE_HOME"),
            Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData) + "\\" + AppName,
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData) + "\\" + AppName
        };
        for (int i = 0; i < candidates.Length; i++)
        {
            string dir = candidates[i];
            if (string.IsNullOrEmpty(dir)) continue;
            try
            {
                Directory.CreateDirectory(dir);
                string probe = Path.Combine(dir, ".write-test");
                File.WriteAllText(probe, "ok");
                File.Delete(probe);
                return dir;
            }
            catch (Exception) { }
        }
        return Path.GetTempPath();
    }

    private static int FreePort()
    {
        try
        {
            TcpListener listener = new TcpListener(IPAddress.Loopback, 0);
            listener.Start();
            int port = ((IPEndPoint)listener.LocalEndpoint).Port;
            listener.Stop();
            return port;
        }
        catch (Exception)
        {
            return 0;
        }
    }

    private static bool WaitForHealth(int port, int timeoutMs)
    {
        int deadline = Environment.TickCount + timeoutMs;
        while (Environment.TickCount < deadline)
        {
            try
            {
                HttpWebRequest request = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + port + "/api/health");
                request.Timeout = 1500;
                request.ReadWriteTimeout = 1500;
                request.Proxy = null;
                using (HttpWebResponse response = (HttpWebResponse)request.GetResponse())
                using (StreamReader reader = new StreamReader(response.GetResponseStream()))
                {
                    string body = reader.ReadToEnd();
                    if (body.IndexOf("\"ok\"", StringComparison.Ordinal) >= 0) return true;
                }
            }
            catch (Exception) { }
            Thread.Sleep(300);
        }
        return false;
    }

    private static void StopServer()
    {
        try
        {
            if (server != null && !server.HasExited)
            {
                server.Kill();
                server.WaitForExit(3000);
            }
        }
        catch (Exception) { }
    }

    private static void ShowError(string message)
    {
        MessageBox.Show(message, AppName, MessageBoxButtons.OK, MessageBoxIcon.Error);
    }
}
