// Agent3D para Windows en un solo programa: con el paquete pegado al final es el instalador; sin él, arranca Agent3D.
// Lo compila construir.py con el compilador de C# que trae Windows (.NET Framework 4, C# 5): no admite sintaxis más nueva.
//
//   Agent3D-Instalar.exe [/silencioso] [/carpeta RUTA] [/sin-accesos]
//   Agent3D.exe [/sin-navegador]          arranca el servidor y se queda junto al reloj
//   Agent3D.exe /cerrar                   cierra el que esté abierto desde esta carpeta
//   Agent3D.exe /desinstalar [/silencioso]

using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Agent3D")]
[assembly: AssemblyProduct("Agent3D")]
[assembly: AssemblyVersion("@VERSION@.0")]
[assembly: AssemblyFileVersion("@VERSION@.0")]

static class Program
{
    public const string Version = "@VERSION@";
    public const string Mark = "agent3d-instalado.txt";  // Solo se borra una carpeta que la tenga
    public static bool Silent;

    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

    [STAThread]
    static int Main(string[] args)
    {
        SetProcessDPIAware();
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Silent = Has(args, "/silencioso");
        try
        {
            if (Has(args, "/borrar")) return Remove.Finish(After(args, "/borrar"));
            if (Has(args, "/desinstalar")) return Remove.Ask();
            if (Has(args, "/cerrar")) { Launcher.CloseRunning(Here()); return 0; }
            using (Stream package = Package.Open())
                if (package != null) return Setup.Run(package, After(args, "/carpeta"), !Has(args, "/sin-accesos"));
            return Launcher.Run(!Has(args, "/sin-navegador"));
        }
        catch (Exception e)
        {
            Say(e.Message, MessageBoxIcon.Error);
            return 1;
        }
    }

    static bool Has(string[] args, string name) { return Array.FindIndex(args, a => a.Equals(name, StringComparison.OrdinalIgnoreCase)) >= 0; }

    static string After(string[] args, string name)
    {
        int i = Array.FindIndex(args, a => a.Equals(name, StringComparison.OrdinalIgnoreCase));
        return i >= 0 && i + 1 < args.Length ? args[i + 1] : null;
    }

    public static string Here() { return Path.GetDirectoryName(Application.ExecutablePath); }

    public static void Say(string text, MessageBoxIcon icon)
    {
        if (Silent) Console.Error.WriteLine(text);
        else MessageBox.Show(text, "Agent3D", MessageBoxButtons.OK, icon);
    }
}

// El paquete va detrás del programa: [exe][zip][longitud del zip, 8 bytes]["AGENT3D1"]
static class Package
{
    public static Stream Open()
    {
        FileStream file = new FileStream(Application.ExecutablePath, FileMode.Open, FileAccess.Read, FileShare.Read);
        byte[] tail = new byte[16];
        file.Seek(-16, SeekOrigin.End);
        file.Read(tail, 0, 16);
        if (Encoding.ASCII.GetString(tail, 8, 8) == "AGENT3D1")
        {
            long size = BitConverter.ToInt64(tail, 0);
            return new Slice(file, file.Length - 16 - size, size);
        }
        file.Dispose();
        return null;
    }

    sealed class Slice : Stream
    {
        readonly Stream inner; readonly long start, size; long at;
        public Slice(Stream inner, long start, long size) { this.inner = inner; this.start = start; this.size = size; }
        public override bool CanRead { get { return true; } }
        public override bool CanSeek { get { return true; } }
        public override bool CanWrite { get { return false; } }
        public override long Length { get { return size; } }
        public override long Position { get { return at; } set { at = value; } }
        public override int Read(byte[] buffer, int offset, int count)
        {
            if (at >= size) return 0;
            inner.Position = start + at;
            int n = inner.Read(buffer, offset, (int)Math.Min(count, size - at));
            at += n;
            return n;
        }
        public override long Seek(long offset, SeekOrigin origin)
        {
            at = origin == SeekOrigin.Begin ? offset : origin == SeekOrigin.Current ? at + offset : size + offset;
            return at;
        }
        public override void Flush() { }
        public override void SetLength(long value) { throw new NotSupportedException(); }
        public override void Write(byte[] buffer, int offset, int count) { throw new NotSupportedException(); }
        protected override void Dispose(bool disposing) { if (disposing) inner.Dispose(); base.Dispose(disposing); }
    }
}

static class Setup
{
    static string Default() { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "Agent3D"); }

    public static int Run(Stream package, string folder, bool links)
    {
        if (Program.Silent)
        {
            Install(package, folder ?? Default(), links, links, delegate { });
            return 0;
        }
        Application.Run(new SetupForm(package, folder ?? Default(), links));
        return 0;
    }

    public static void Install(Stream package, string folder, bool desktop, bool menu, Action<double, string> report)
    {
        folder = Path.GetFullPath(folder).TrimEnd('\\');
        bool exists = Directory.Exists(folder) && Directory.GetFileSystemEntries(folder).Length > 0;
        if (exists && !File.Exists(Path.Combine(folder, Program.Mark)))
            throw new InvalidOperationException("La carpeta «" + folder + "» ya tiene otras cosas dentro. Elige una vacía.");
        using (ZipArchive zip = new ZipArchive(package, ZipArchiveMode.Read))
        {
            long total = 0, done = 0;
            foreach (ZipArchiveEntry e in zip.Entries) total += e.Length;
            long free = new DriveInfo(Path.GetPathRoot(folder)).AvailableFreeSpace;
            if (free < total + (200L << 20))
                throw new InvalidOperationException("Faltan unos " + ((total + (200L << 20) - free) >> 20) + " MB libres en el disco " + Path.GetPathRoot(folder));
            if (exists) { report(0, "Cerrando el Agent3D que estaba abierto"); Launcher.CloseRunning(folder); }
            string fresh = folder + ".nuevo", old = folder + ".anterior";
            Files.Delete(fresh); Files.Delete(old);
            Directory.CreateDirectory(fresh);
            byte[] buffer = new byte[1 << 17];
            try
            {
                foreach (ZipArchiveEntry e in zip.Entries)
                {
                    string target = Path.GetFullPath(Path.Combine(fresh, e.FullName));
                    if (!target.StartsWith(fresh + "\\", StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("El instalador está dañado.");
                    if (e.FullName.EndsWith("/")) { Directory.CreateDirectory(target); continue; }
                    Directory.CreateDirectory(Path.GetDirectoryName(target));
                    using (Stream from = e.Open())
                    using (FileStream to = new FileStream(target, FileMode.Create, FileAccess.Write, FileShare.None, 1 << 17))
                        for (int n; (n = from.Read(buffer, 0, buffer.Length)) > 0; done += n) to.Write(buffer, 0, n);
                    report((double)done / total, "Copiando los archivos");
                }
                // Lo nuevo entra cuando está entero: si algo falla antes, sigue valiendo lo que había
                if (Directory.Exists(folder)) Files.Move(folder, old);
                try { Files.Move(fresh, folder); }
                catch { if (Directory.Exists(old)) Files.Move(old, folder); throw; }
            }
            catch { Files.Delete(fresh); throw; }
            Files.Delete(old);
            report(1, "Terminando");
            if (menu) Windows.Register(folder, total);
            if (menu) Windows.Link(Environment.SpecialFolder.Programs, folder);
            if (desktop) Windows.Link(Environment.SpecialFolder.DesktopDirectory, folder);
        }
    }
}

static class Files
{
    // El antivirus puede retener un momento lo recién escrito
    public static void Move(string from, string to) { Retry(delegate { Directory.Move(from, to); }); }

    public static void Delete(string folder) { if (Directory.Exists(folder)) Retry(delegate { if (Directory.Exists(folder)) Directory.Delete(folder, true); }); }

    static void Retry(Action work)
    {
        for (int i = 0; ; i++)
            try { work(); return; }
            catch (Exception e) { if (i >= 20 || !(e is IOException || e is UnauthorizedAccessException)) throw; Thread.Sleep(500); }
    }
}

// Lo único que se toca fuera de la carpeta: dos accesos directos y la ficha de «Aplicaciones instaladas», solo para este usuario
static class Windows
{
    const string Key = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\Agent3D";

    static string PathOf(Environment.SpecialFolder where) { return Path.Combine(Environment.GetFolderPath(where), "Agent3D.lnk"); }

    static object Shell(out object link, string path)
    {
        Type type = Type.GetTypeFromProgID("WScript.Shell");
        object shell = Activator.CreateInstance(type);
        link = type.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { path });
        return shell;
    }

    public static void Link(Environment.SpecialFolder where, string folder)
    {
        object link;
        Shell(out link, PathOf(where));
        Type type = link.GetType();
        Action<string, string> set = (name, value) => type.InvokeMember(name, BindingFlags.SetProperty, null, link, new object[] { value });
        set("TargetPath", Path.Combine(folder, "Agent3D.exe"));
        set("WorkingDirectory", folder);
        set("Description", "Armar, mover y probar piezas en 3D");
        type.InvokeMember("Save", BindingFlags.InvokeMethod, null, link, null);
    }

    public static void Unlink(string folder)
    {
        foreach (Environment.SpecialFolder where in new[] { Environment.SpecialFolder.Programs, Environment.SpecialFolder.DesktopDirectory })
        {
            if (!File.Exists(PathOf(where))) continue;
            object link;
            Shell(out link, PathOf(where));  // De otra copia de Agent3D no se borra nada
            string target = (string)link.GetType().InvokeMember("TargetPath", BindingFlags.GetProperty, null, link, null);
            if (target.StartsWith(folder + "\\", StringComparison.OrdinalIgnoreCase)) File.Delete(PathOf(where));
        }
        using (RegistryKey key = Registry.CurrentUser.OpenSubKey(Key))
            if (key == null || !folder.Equals(key.GetValue("InstallLocation") as string, StringComparison.OrdinalIgnoreCase)) return;
        Registry.CurrentUser.DeleteSubKeyTree(Key, false);
    }

    public static void Register(string folder, long bytes)
    {
        string exe = Path.Combine(folder, "Agent3D.exe");
        using (RegistryKey key = Registry.CurrentUser.CreateSubKey(Key))
        {
            key.SetValue("DisplayName", "Agent3D");
            key.SetValue("DisplayVersion", Program.Version);
            key.SetValue("DisplayIcon", exe);
            key.SetValue("InstallLocation", folder);
            key.SetValue("UninstallString", "\"" + exe + "\" /desinstalar");
            key.SetValue("QuietUninstallString", "\"" + exe + "\" /desinstalar /silencioso");
            key.SetValue("EstimatedSize", (int)(bytes >> 10), RegistryValueKind.DWord);
            key.SetValue("NoModify", 1, RegistryValueKind.DWord);
            key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
        }
    }
}

static class Remove
{
    public static int Ask()
    {
        string folder = Program.Here();
        if (!File.Exists(Path.Combine(folder, Program.Mark))) throw new InvalidOperationException("Esta carpeta no la creó el instalador: no se borra nada.");
        if (!Program.Silent && MessageBox.Show("Se quitará Agent3D de este equipo.\n\nTus proyectos no se borran: siguen en\n" + Launcher.Home(),
                "Quitar Agent3D", MessageBoxButtons.OKCancel, MessageBoxIcon.Question) != DialogResult.OK) return 2;
        Launcher.CloseRunning(folder);
        // Un programa no puede borrarse a sí mismo: acaba el trabajo una copia desde la carpeta temporal
        string copy = Path.Combine(Path.GetTempPath(), "Agent3D-quitar-" + Guid.NewGuid().ToString("N").Substring(0, 8) + ".exe");
        File.Copy(Application.ExecutablePath, copy);
        ProcessStartInfo start = new ProcessStartInfo(copy, "/borrar \"" + folder + "\"" + (Program.Silent ? " /silencioso" : ""));
        start.UseShellExecute = false;
        start.WorkingDirectory = Path.GetTempPath();
        Process.Start(start);
        return 0;
    }

    public static int Finish(string folder)
    {
        if (folder == null || !File.Exists(Path.Combine(folder, Program.Mark))) return 1;
        folder = Path.GetFullPath(folder).TrimEnd('\\');
        Windows.Unlink(folder);
        Files.Delete(folder);
        Program.Say("Agent3D se ha quitado.\n\nTus proyectos siguen en\n" + Launcher.Home(), MessageBoxIcon.Information);
        ProcessStartInfo clean = new ProcessStartInfo("cmd.exe", "/d /c ping -n 3 127.0.0.1 >nul & del \"" + Application.ExecutablePath + "\"");
        clean.UseShellExecute = false;
        clean.CreateNoWindow = true;
        Process.Start(clean);
        return 0;
    }
}

static class Launcher
{
    static Process server;
    static int port;

    public static string Home()
    {
        string home = Environment.GetEnvironmentVariable("AGENT3D_HOME");
        return string.IsNullOrEmpty(home) ? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "Agent3D") : home;
    }

    static string Name(string folder)
    {
        using (SHA256 sha = SHA256.Create())
            return "Agent3D-" + BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(folder.TrimEnd('\\').ToLowerInvariant()))).Replace("-", "").Substring(0, 16);
    }

    public static void CloseRunning(string folder)
    {
        EventWaitHandle ask;
        if (!EventWaitHandle.TryOpenExisting(Name(folder) + "-cerrar", out ask)) return;
        ask.Set();
        for (int i = 0; i < 60; i++)
        {
            Mutex alive;
            if (!Mutex.TryOpenExisting(Name(folder), out alive)) return;
            alive.Dispose();
            Thread.Sleep(500);
        }
        throw new InvalidOperationException("Agent3D sigue abierto. Ciérralo desde su icono, junto al reloj, y prueba otra vez.");
    }

    public static int Run(bool browser)
    {
        string name = Name(Program.Here());
        bool first;
        using (Mutex alive = new Mutex(true, name, out first))
        using (EventWaitHandle close = new EventWaitHandle(false, EventResetMode.AutoReset, name + "-cerrar"))
        using (EventWaitHandle show = new EventWaitHandle(false, EventResetMode.AutoReset, name + "-abrir"))
        {
            if (!first) { show.Set(); return 0; }  // Ya está en marcha: que enseñe su ventana
            Application.Run(new Tray(close, show, browser));
            return Tray.Code;
        }
    }

    public static void Start()
    {
        int asked;
        port = int.TryParse(Environment.GetEnvironmentVariable("AGENT3D_PORT"), out asked) ? asked : 8100;
        while (!Free(port) && port < 65000) port++;
        string here = Program.Here(), home = Home();
        Directory.CreateDirectory(home);
        ProcessStartInfo start = new ProcessStartInfo(Path.Combine(here, "python", "python.exe"), "-I -X utf8 -m agent3d.cli serve --port " + port);
        start.UseShellExecute = false;
        start.CreateNoWindow = true;
        start.WorkingDirectory = home;
        start.RedirectStandardOutput = start.RedirectStandardError = true;
        start.StandardOutputEncoding = start.StandardErrorEncoding = Encoding.UTF8;
        start.EnvironmentVariables["PATH"] = Path.Combine(here, "node") + ";" + Environment.GetEnvironmentVariable("PATH");
        start.EnvironmentVariables["AGENT3D_SYNC"] = "0";
        start.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";  // Los procesos que abre el servidor tampoco miran otro Python
        start.EnvironmentVariables.Remove("PYTHONPATH");
        start.EnvironmentVariables.Remove("PYTHONHOME");
        StreamWriter log = new StreamWriter(LogPath(), false, new UTF8Encoding(false));
        log.AutoFlush = true;
        DataReceivedEventHandler write = delegate(object s, DataReceivedEventArgs e) { if (e.Data != null) lock (log) log.WriteLine(e.Data); };
        server = new Process();
        server.StartInfo = start;
        server.OutputDataReceived += write;
        server.ErrorDataReceived += write;
        server.Start();
        Job.Tie(server);
        server.BeginOutputReadLine();
        server.BeginErrorReadLine();
    }

    public static string LogPath() { return Path.Combine(Home(), "registro.txt"); }
    public static string Url() { return "http://127.0.0.1:" + port + "/"; }
    public static bool Dead() { return server.HasExited; }

    static bool Free(int p)
    {
        try
        {
            System.Net.Sockets.TcpListener probe = new System.Net.Sockets.TcpListener(IPAddress.Loopback, p);
            probe.ExclusiveAddressUse = true;
            probe.Start(); probe.Stop();
            return true;
        }
        catch (System.Net.Sockets.SocketException) { return false; }
    }

    public static string Get(string path, int ms)
    {
        HttpWebRequest ask = (HttpWebRequest)WebRequest.Create(Url() + path);
        ask.Proxy = null;
        ask.Timeout = ms;
        using (WebResponse reply = ask.GetResponse())
        using (StreamReader reader = new StreamReader(reply.GetResponseStream())) return reader.ReadToEnd();
    }

    public static bool Unsaved()
    {
        try { return System.Text.RegularExpressions.Regex.IsMatch(Get("api/state", 4000), "\"dirty\":\\s*true"); }
        catch (Exception) { return false; }
    }

    public static void Stop() { if (server != null && !server.HasExited) { server.Kill(); server.WaitForExit(5000); } }
}

// Si el lanzador se cierra, aunque sea a la fuerza, Windows cierra con él el servidor y las placas emuladas
static class Job
{
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CreateJobObject(IntPtr security, string name);
    [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr job, int kind, byte[] info, int size);
    [DllImport("kernel32.dll")] static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    static IntPtr job;

    public static void Tie(Process p)
    {
        job = CreateJobObject(IntPtr.Zero, null);
        byte[] info = new byte[IntPtr.Size == 8 ? 144 : 112];  // JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        BitConverter.GetBytes(0x2000).CopyTo(info, 16);        // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        SetInformationJobObject(job, 9, info, info.Length);
        AssignProcessToJobObject(job, p.Handle);
    }
}

sealed class Tray : ApplicationContext
{
    public static int Code;
    readonly NotifyIcon icon = new NotifyIcon();
    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
    readonly EventWaitHandle close, show;
    readonly bool browser;
    readonly Stopwatch clock = Stopwatch.StartNew();
    Form splash;
    bool ready, asking;

    public Tray(EventWaitHandle close, EventWaitHandle show, bool browser)
    {
        this.close = close; this.show = show; this.browser = browser;
        Launcher.Start();
        icon.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        icon.Text = "Agent3D: abriendo";
        icon.ContextMenuStrip = new ContextMenuStrip();
        icon.ContextMenuStrip.Items.Add("Abrir Agent3D", null, delegate { OpenPage(); });
        icon.ContextMenuStrip.Items.Add("Carpeta de tus proyectos", null, delegate { Process.Start("explorer.exe", "\"" + Launcher.Home() + "\""); });
        icon.ContextMenuStrip.Items.Add("Cerrar Agent3D", null, delegate { Quit(true); });
        icon.DoubleClick += delegate { OpenPage(); };
        icon.Visible = true;
        if (browser) { splash = Ui.Splash(); splash.Show(); }
        timer.Interval = 250;
        timer.Tick += delegate { Tick(); };
        timer.Start();
    }

    void Tick()
    {
        if (asking) return;
        if (close.WaitOne(0)) { Quit(false); return; }
        if (show.WaitOne(0) && ready) OpenPage();
        if (Launcher.Dead()) { Fail("Agent3D se ha cerrado solo."); return; }
        if (ready) return;
        try { Launcher.Get("api/health", 200); }
        catch (WebException) { if (clock.Elapsed.TotalSeconds > 180) Fail("Agent3D no ha podido arrancar."); return; }
        ready = true;
        timer.Interval = 500;
        icon.Text = "Agent3D";
        if (splash != null) { splash.Close(); splash = null; }
        if (browser)
        {
            OpenPage();
            icon.ShowBalloonTip(6000, "Agent3D está abierto", "Se cierra desde este icono, junto al reloj.", ToolTipIcon.None);
        }
    }

    void OpenPage() { if (ready) Process.Start(Launcher.Url()); }

    void Fail(string text)
    {
        asking = true;
        if (splash != null) splash.Close();
        Program.Say(text + "\n\nLo que pasó está en\n" + Launcher.LogPath(), MessageBoxIcon.Error);
        Code = 1;
        End();
    }

    void Quit(bool ask)
    {
        asking = true;
        if (ask && ready && Launcher.Unsaved() && MessageBox.Show("Hay cambios sin guardar. Si cierras ahora se pierden.", "Cerrar Agent3D",
                MessageBoxButtons.OKCancel, MessageBoxIcon.Warning) != DialogResult.OK) { asking = false; return; }
        End();
    }

    void End()
    {
        timer.Stop();
        icon.Visible = false;
        Launcher.Stop();
        ExitThread();
    }
}

static class Ui
{
    public static readonly Color Paper = Color.FromArgb(250, 250, 248), Ink = Color.FromArgb(28, 31, 36), Blue = Color.FromArgb(23, 87, 156);

    public static Form Window(string title, int width, int height)
    {
        Form form = new Form();
        form.Font = new Font("Segoe UI", 10f);
        form.AutoScaleDimensions = new SizeF(96, 96);
        form.AutoScaleMode = AutoScaleMode.Dpi;
        form.Text = title;
        form.ClientSize = new Size(width, height);
        form.BackColor = Paper;
        form.ForeColor = Ink;
        form.StartPosition = FormStartPosition.CenterScreen;
        form.FormBorderStyle = FormBorderStyle.FixedDialog;
        form.MaximizeBox = false;
        form.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        return form;
    }

    public static void Logo(Form form, int x, int y, int size)
    {
        PictureBox box = new PictureBox();
        box.Image = Image.FromStream(System.Reflection.Assembly.GetExecutingAssembly().GetManifestResourceStream("logo.png"));
        box.SizeMode = PictureBoxSizeMode.Zoom;
        box.SetBounds(x, y, size, size);
        form.Controls.Add(box);
    }

    public static Label Text(Form form, string text, int x, int y, int width, int height, float size, bool bold)
    {
        Label label = new Label();
        label.Text = text;
        label.SetBounds(x, y, width, height);
        label.Font = new Font("Segoe UI", size, bold ? FontStyle.Bold : FontStyle.Regular);
        form.Controls.Add(label);
        return label;
    }

    public static Button Button(Form form, string text, int x, int y, int width, bool main)
    {
        Button b = new Button();
        b.Text = text;
        b.SetBounds(x, y, width, 36);
        b.FlatStyle = FlatStyle.Flat;
        b.FlatAppearance.BorderColor = main ? Blue : Color.FromArgb(190, 194, 200);
        if (main) { b.BackColor = Blue; b.ForeColor = Color.White; }
        form.Controls.Add(b);
        return b;
    }

    public static Form Splash()
    {
        Form form = Window("Agent3D", 340, 96);
        form.ControlBox = false;
        form.SuspendLayout();
        Logo(form, 20, 20, 56);
        Text(form, "Abriendo Agent3D…", 92, 20, 232, 28, 12f, true);
        ProgressBar bar = new ProgressBar();
        bar.Style = ProgressBarStyle.Marquee;
        bar.SetBounds(94, 60, 222, 8);
        form.Controls.Add(bar);
        form.ResumeLayout();
        return form;
    }
}

sealed class SetupForm : Form
{
    readonly Label title, body, where;
    readonly CheckBox desktop;
    readonly Button go, change;
    readonly ProgressBar bar;
    readonly BackgroundWorker worker = new BackgroundWorker();
    string folder;
    bool finished;

    public SetupForm(Stream package, string folder, bool links)
    {
        this.folder = folder;
        SuspendLayout();
        Font = new Font("Segoe UI", 10f);
        AutoScaleDimensions = new SizeF(96, 96);
        AutoScaleMode = AutoScaleMode.Dpi;
        Text = "Instalar Agent3D";
        ClientSize = new Size(520, 286);
        BackColor = Ui.Paper;
        ForeColor = Ui.Ink;
        StartPosition = FormStartPosition.CenterScreen;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        bool update = File.Exists(Path.Combine(folder, Program.Mark));
        title = Ui.Text(this, update ? "Actualizar Agent3D" : "Instalar Agent3D", 74, 20, 418, 34, 15f, true);
        Ui.Logo(this, 26, 17, 38);
        body = Ui.Text(this, "Trae todo lo que necesita. No pide permisos de administrador y se quita desde\nConfiguración > Aplicaciones, sin borrar tus proyectos.", 28, 62, 470, 44, 9.5f, false);
        where = Ui.Text(this, folder, 28, 122, 360, 40, 9.5f, false);
        change = Ui.Button(this, "Cambiar", 398, 116, 94, false);
        change.Click += delegate
        {
            using (FolderBrowserDialog ask = new FolderBrowserDialog())
            {
                ask.Description = "Dónde se instala Agent3D";
                if (ask.ShowDialog(this) != DialogResult.OK) return;
                this.folder = ask.SelectedPath.EndsWith("Agent3D", StringComparison.OrdinalIgnoreCase) ? ask.SelectedPath : Path.Combine(ask.SelectedPath, "Agent3D");
                where.Text = this.folder;
            }
        };
        desktop = new CheckBox();
        desktop.Text = "Poner un icono en el escritorio";
        desktop.Checked = links;
        desktop.SetBounds(28, 172, 400, 28);
        Controls.Add(desktop);
        bar = new ProgressBar();
        bar.SetBounds(28, 180, 464, 10);
        bar.Maximum = 1000;
        bar.Visible = false;
        Controls.Add(bar);
        go = Ui.Button(this, update ? "Actualizar" : "Instalar", 372, 226, 120, true);
        AcceptButton = go;
        go.Click += delegate
        {
            if (finished)
            {
                ProcessStartInfo start = new ProcessStartInfo(Path.Combine(this.folder, "Agent3D.exe"));
                start.WorkingDirectory = this.folder;
                start.UseShellExecute = false;
                Process.Start(start);
                Close();
                return;
            }
            go.Enabled = false; change.Visible = desktop.Visible = false; bar.Visible = true;
            worker.RunWorkerAsync();
        };
        worker.WorkerReportsProgress = true;
        worker.DoWork += delegate
        {
            int last = -1;
            Setup.Install(package, this.folder, links && desktop.Checked, links, delegate(double part, string text)
            {
                int now = (int)(part * 1000);
                if (now != last) worker.ReportProgress(last = now, text);
            });
        };
        worker.ProgressChanged += delegate(object s, ProgressChangedEventArgs e) { bar.Value = Math.Min(1000, e.ProgressPercentage); body.Text = (string)e.UserState + "…"; };
        worker.RunWorkerCompleted += delegate(object s, RunWorkerCompletedEventArgs e)
        {
            go.Enabled = true;
            bar.Visible = false;
            if (e.Error != null)
            {
                title.Text = "No se ha podido instalar";
                body.Text = e.Error.Message;
                change.Visible = desktop.Visible = true;
                go.Text = "Reintentar";
                return;
            }
            finished = true;
            title.Text = "Agent3D está instalado";
            body.Text = "Lo tienes en el menú Inicio" + (desktop.Checked ? " y en el escritorio" : "") + ". Tus proyectos se guardan en\n" + Launcher.Home();
            where.Text = "";
            go.Text = "Abrir Agent3D";
        };
        FormClosing += delegate(object s, FormClosingEventArgs e) { if (worker.IsBusy) e.Cancel = true; };  // A medias no se cierra
        ResumeLayout();
    }
}
