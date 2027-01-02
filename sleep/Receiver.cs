using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using Microsoft.Win32;

// A single power action. No command strings or filenames come from the network.
static class Receiver {
    const int Port = 41974;
    static UdpClient udp;
    static byte[] secret;
    static readonly object gate = new object();
    static readonly Dictionary<string, DateTime> grants = new Dictionary<string, DateTime>();
    static readonly RandomNumberGenerator rng = RandomNumberGenerator.Create();
    static IPEndPoint peer;
    static string request;
    static DateTime started;
    static bool simulation;

    static string Sign(string message) {
        using (var mac = new HMACSHA256(secret))
            return Convert.ToBase64String(mac.ComputeHash(Encoding.ASCII.GetBytes(message)));
    }
    static bool Valid(string msg, string tag) {
        string expected = Sign(msg);
        if (tag.Length != expected.Length) return false;
        int diff = 0;
        for (int i=0; i<tag.Length; i++) diff |= tag[i] ^ expected[i];
        return diff == 0;
    }
    static void Send(IPEndPoint dest, string kind, string id, string data) {
        string body = "Y7.1 " + kind + " " + id + " " + data;
        byte[] bytes = Encoding.ASCII.GetBytes(body + " " + Sign(body));
        try { udp.Send(bytes, bytes.Length, dest); } catch (SocketException) {}
    }
    static void Power(object sender, PowerModeChangedEventArgs e) {
        lock (gate) {
            if (e.Mode == PowerModes.StatusChange) return;
            grants.Clear();
            if (e.Mode == PowerModes.Suspend && peer != null &&
                DateTime.UtcNow - started < TimeSpan.FromSeconds(30)) {
                for (int i=0; i<3; i++) Send(peer, "suspending", request, "-");
            }
            peer = null;
        }
    }
    static bool Local(IPAddress ip) {
        byte[] x = ip.GetAddressBytes();
        return IPAddress.IsLoopback(ip) || x[0]==10 || (x[0]==192 && x[1]==168)
            || (x[0]==172 && x[1]>=16 && x[1]<=31);
    }
    static void Handle(byte[] packet, IPEndPoint src) {
        if (!Local(src.Address) || packet.Length > 200) return;
        string wire = Encoding.ASCII.GetString(packet);
        string[] f = wire.Split(' ');
        if (f.Length!=5 || f[0]!="Y7.1" || f[2].Length!=32 ||
            !Valid(wire.Substring(0, wire.LastIndexOf(' ')), f[4])) return;
        DateTime now = DateTime.UtcNow;
        if (peer!=null && (now<started || now-started>TimeSpan.FromSeconds(30))) peer=null;
        if (f[1]=="probe" && f[3]=="-") {
            if (peer!=null) { Send(src,"busy",f[2],"-"); return; }
            var nonce = new byte[16];
            rng.GetBytes(nonce);
            string challenge = Convert.ToBase64String(nonce);
            if (grants.Count >= 64) grants.Clear();
            grants[src.ToString()+" "+f[2]+" "+challenge] = now;
            Send(src,"ready",f[2],challenge);
            return;
        }
        if (f[1]!="hibernate" || peer!=null) return;
        DateTime when;
        if (!grants.TryGetValue(src.ToString()+" "+f[2]+" "+f[3], out when)
            || now<when || now-when>TimeSpan.FromSeconds(5)) return;
        grants.Clear();
        if (simulation) { Send(src,"simulated",f[2],"-"); return; }
        peer=src; request=f[2]; started=now;
        try {
            var info = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory,"shutdown.exe"),"/h");
            info.UseShellExecute=false;
            info.CreateNoWindow=true;
            using (Process p = Process.Start(info)) {
                Send(src,"sent",request,"-");
                if (p.WaitForExit(350) && p.ExitCode!=0) {
                    Send(src,"failed",request,"-"); peer=null;
                }
            }
        } catch (System.ComponentModel.Win32Exception) {
            Send(src,"failed",request,"-"); peer=null;
        }
    }
    static int Main(string[] args) {
        simulation = args.Length==1 && args[0]=="--simulate";
        if (!simulation && (args.Length != 1 || args[0] != "--listen")) return 1;
        string dir=AppDomain.CurrentDomain.BaseDirectory;
        secret=File.ReadAllBytes(Path.Combine(dir, simulation ? "test.key" : "pair.key"));
        if (secret.Length!=32) return 2;
        udp = new UdpClient(AddressFamily.InterNetwork);
        udp.ExclusiveAddressUse=true;
        try { udp.Client.Bind(new IPEndPoint(simulation ? IPAddress.Loopback : IPAddress.Any, simulation ? Port+1 : Port)); }
        catch (SocketException) { return 3; }
        SystemEvents.PowerModeChanged += Power;
        while (true) {
            IPEndPoint src = new IPEndPoint(IPAddress.Any,0);
            try {
                byte[] packet=udp.Receive(ref src);
                lock (gate) Handle(packet,src);
            } catch (SocketException) { System.Threading.Thread.Sleep(100); }
        }
    }
}
