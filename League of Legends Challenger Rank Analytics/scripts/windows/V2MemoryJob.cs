using System;
using System.Collections;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;

namespace LolAnalytics.TrainingV2
{
    public sealed class JobSnapshot
    {
        public int[] ProcessIds { get; set; }
        public long PrivateBytes { get; set; }
        public long WorkingSetBytes { get; set; }
        public ulong KernelPeakJobMemoryBytes { get; set; }
        public uint TotalAssignedProcesses { get; set; }
        public bool RootExited { get; set; }
        public uint RootExitCode { get; set; }
    }

    // A private, non-breakaway, kill-on-close job. No elevation or token changes.
    public sealed class WindowsMemoryJob : IDisposable
    {
        const uint JobMemory = 0x00000200, KillOnClose = 0x00002000;
        const uint Suspended = 0x00000004, NoWindow = 0x08000000, UnicodeEnvironment = 0x00000400;
        IntPtr job = IntPtr.Zero, process = IntPtr.Zero;
        bool disposed;
        public uint RootProcessId { get; private set; }
        public bool AssignedBeforeResume { get; private set; }
        public bool WorkerResumed { get; private set; }
        public ulong LimitBytes { get; private set; }

        [StructLayout(LayoutKind.Sequential)] struct BasicLimits
        {
            public long PerProcessUserTimeLimit, PerJobUserTimeLimit;
            public uint LimitFlags;
            public UIntPtr MinimumWorkingSetSize, MaximumWorkingSetSize;
            public uint ActiveProcessLimit;
            public UIntPtr Affinity;
            public uint PriorityClass, SchedulingClass;
        }
        [StructLayout(LayoutKind.Sequential)] struct IoCounters
        {
            public ulong ReadOperationCount, WriteOperationCount, OtherOperationCount;
            public ulong ReadTransferCount, WriteTransferCount, OtherTransferCount;
        }
        [StructLayout(LayoutKind.Sequential)] struct ExtendedLimits
        {
            public BasicLimits BasicLimitInformation;
            public IoCounters IoInfo;
            public UIntPtr ProcessMemoryLimit, JobMemoryLimit, PeakProcessMemoryUsed, PeakJobMemoryUsed;
        }
        [StructLayout(LayoutKind.Sequential)] struct Accounting
        {
            public long TotalUserTime, TotalKernelTime, ThisPeriodTotalUserTime, ThisPeriodTotalKernelTime;
            public uint TotalPageFaultCount, TotalProcesses, ActiveProcesses, TotalTerminatedProcesses;
        }
        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] struct StartupInfo
        {
            public uint cb;
            public string lpReserved, lpDesktop, lpTitle;
            public uint dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
            public short wShowWindow, cbReserved2;
            public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
        }
        [StructLayout(LayoutKind.Sequential)] struct ProcessInformation
        {
            public IntPtr hProcess, hThread;
            public uint dwProcessId, dwThreadId;
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern IntPtr CreateJobObject(IntPtr attributes, string name);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool SetInformationJobObject(IntPtr job, int type, ref ExtendedLimits info, uint length);
        [DllImport("kernel32.dll", EntryPoint = "QueryInformationJobObject", SetLastError = true)]
        static extern bool QueryLimits(IntPtr job, int type, out ExtendedLimits info, uint length, out uint returned);
        [DllImport("kernel32.dll", EntryPoint = "QueryInformationJobObject", SetLastError = true)]
        static extern bool QueryAccounting(IntPtr job, int type, out Accounting info, uint length, out uint returned);
        [DllImport("kernel32.dll", EntryPoint = "QueryInformationJobObject", SetLastError = true)]
        static extern bool QueryRaw(IntPtr job, int type, IntPtr info, uint length, out uint returned);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool IsProcessInJob(IntPtr process, IntPtr job, out bool result);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern bool CreateProcessW(string application, StringBuilder commandLine,
            IntPtr processAttributes, IntPtr threadAttributes, bool inheritHandles, uint flags,
            IntPtr environment, string directory, ref StartupInfo startup, out ProcessInformation info);
        [DllImport("kernel32.dll", SetLastError = true)] static extern uint ResumeThread(IntPtr thread);
        [DllImport("kernel32.dll", SetLastError = true)] static extern bool GetExitCodeProcess(IntPtr process, out uint code);
        [DllImport("kernel32.dll", SetLastError = true)] static extern uint WaitForSingleObject(IntPtr handle, uint milliseconds);
        [DllImport("kernel32.dll", SetLastError = true)] static extern bool TerminateJobObject(IntPtr job, uint code);
        [DllImport("kernel32.dll", SetLastError = true)] static extern bool TerminateProcess(IntPtr process, uint code);
        [DllImport("kernel32.dll", SetLastError = true)] static extern bool CloseHandle(IntPtr handle);

        static Win32Exception NativeError(string operation)
        {
            int code = Marshal.GetLastWin32Error();
            return new Win32Exception(code, operation + " failed (Win32 " + code + ")");
        }

        public WindowsMemoryJob(ulong limitBytes)
        {
            if (Environment.OSVersion.Platform != PlatformID.Win32NT || IntPtr.Size != 8)
                throw new PlatformNotSupportedException("Windows x64 is required");
            if (limitBytes == 0 || limitBytes > 12000000000UL)
                throw new ArgumentOutOfRangeException("limitBytes");
            // Windows accounts commitment in pages. Round down, never above budget.
            ulong pageSize = (ulong)Environment.SystemPageSize;
            ulong effectiveLimit = limitBytes / pageSize * pageSize;
            if (effectiveLimit == 0) throw new ArgumentOutOfRangeException("limitBytes");
            job = CreateJobObject(IntPtr.Zero, null);
            if (job == IntPtr.Zero) throw NativeError("CreateJobObject");
            try
            {
                ExtendedLimits limits = new ExtendedLimits();
                limits.BasicLimitInformation.LimitFlags = JobMemory | KillOnClose;
                limits.JobMemoryLimit = new UIntPtr(effectiveLimit);
                if (!SetInformationJobObject(job, 9, ref limits, (uint)Marshal.SizeOf<ExtendedLimits>()))
                    throw NativeError("SetInformationJobObject");
                ExtendedLimits actual; uint returned;
                if (!QueryLimits(job, 9, out actual, (uint)Marshal.SizeOf<ExtendedLimits>(), out returned))
                    throw NativeError("QueryInformationJobObject(limits)");
                if (actual.JobMemoryLimit.ToUInt64() != effectiveLimit ||
                    (actual.BasicLimitInformation.LimitFlags & (JobMemory | KillOnClose)) != (JobMemory | KillOnClose))
                    throw new InvalidOperationException("The requested job limit was not installed");
                LimitBytes = effectiveLimit;
            }
            catch { CloseHandle(job); job = IntPtr.Zero; throw; }
        }

        // Windows argument quoting, without cmd.exe or PowerShell -Command.
        public static string QuoteArgument(string value)
        {
            if (value == null) throw new ArgumentNullException("value");
            StringBuilder result = new StringBuilder("\""); int slashes = 0;
            foreach (char c in value)
            {
                if (c == '\\') { slashes++; continue; }
                if (c == '"') result.Append('\\', slashes * 2 + 1).Append('"');
                else result.Append('\\', slashes).Append(c);
                slashes = 0;
            }
            return result.Append('\\', slashes * 2).Append('"').ToString();
        }

        static IntPtr MakeEnvironment(string[] names, string[] values)
        {
            if (names.Length != values.Length) throw new ArgumentException("Environment arrays differ");
            SortedDictionary<string, string> environment = new SortedDictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (DictionaryEntry entry in Environment.GetEnvironmentVariables())
                environment[(string)entry.Key] = (string)entry.Value;
            for (int i = 0; i < names.Length; i++)
            {
                if (String.IsNullOrEmpty(names[i]) || names[i].Contains("=") || names[i].Contains("\0") || values[i].Contains("\0"))
                    throw new ArgumentException("Invalid environment override");
                environment[names[i]] = values[i];
            }
            StringBuilder block = new StringBuilder();
            foreach (KeyValuePair<string, string> entry in environment)
                block.Append(entry.Key).Append('=').Append(entry.Value).Append('\0');
            block.Append('\0');
            return Marshal.StringToHGlobalUni(block.ToString());
        }

        public void Start(string executable, string[] arguments, string directory, string[] environmentNames, string[] environmentValues)
        {
            if (disposed || job == IntPtr.Zero) throw new ObjectDisposedException("WindowsMemoryJob");
            if (process != IntPtr.Zero) throw new InvalidOperationException("This job already has a root worker");
            StringBuilder command = new StringBuilder(QuoteArgument(executable));
            foreach (string argument in arguments) command.Append(' ').Append(QuoteArgument(argument));
            if (command.Length >= 32767) throw new ArgumentException("Command line too long");
            StartupInfo startup = new StartupInfo();
            startup.cb = (uint)Marshal.SizeOf<StartupInfo>(); startup.dwFlags = 1; startup.wShowWindow = 0;
            ProcessInformation created = new ProcessInformation();
            IntPtr environment = MakeEnvironment(environmentNames, environmentValues);
            try
            {
                if (!CreateProcessW(executable, command, IntPtr.Zero, IntPtr.Zero, false,
                    Suspended | NoWindow | UnicodeEnvironment, environment, directory, ref startup, out created))
                    throw NativeError("CreateProcessW");
                process = created.hProcess; RootProcessId = created.dwProcessId;
                if (!AssignProcessToJobObject(job, process)) throw NativeError("AssignProcessToJobObject");
                bool member;
                if (!IsProcessInJob(process, job, out member)) throw NativeError("IsProcessInJob");
                if (!member) throw new InvalidOperationException("Worker is not in the limited job");
                AssignedBeforeResume = true;
                uint previous = ResumeThread(created.hThread);
                if (previous == UInt32.MaxValue) throw NativeError("ResumeThread");
                if (previous != 1) throw new InvalidOperationException("Unexpected worker suspend count");
                WorkerResumed = true;
            }
            catch
            {
                if (process != IntPtr.Zero)
                {
                    // Also covers failure before assignment: never leave a suspended orphan.
                    TerminateProcess(process, 91); WaitForSingleObject(process, 5000);
                    CloseHandle(process); process = IntPtr.Zero;
                }
                throw;
            }
            finally
            {
                if (created.hThread != IntPtr.Zero) CloseHandle(created.hThread);
                Marshal.FreeHGlobal(environment);
            }
        }

        int[] ReadProcessIds()
        {
            int capacity = 16;
            while (capacity <= 65536)
            {
                int bytes = checked(8 + capacity * IntPtr.Size);
                IntPtr buffer = Marshal.AllocHGlobal(bytes);
                try
                {
                    uint returned;
                    bool success = QueryRaw(job, 3, buffer, (uint)bytes, out returned);
                    int error = success ? 0 : Marshal.GetLastWin32Error();
                    if (!success && error != 234) throw new Win32Exception(error, "Query job process IDs failed");
                    int assigned = Marshal.ReadInt32(buffer, 0), count = Marshal.ReadInt32(buffer, 4);
                    if (!success || count < assigned || count > capacity)
                    { capacity = Math.Max(capacity * 2, assigned + 8); continue; }
                    int[] ids = new int[count];
                    for (int i = 0; i < count; i++)
                        ids[i] = checked((int)Marshal.ReadIntPtr(buffer, 8 + i * IntPtr.Size).ToInt64());
                    return ids;
                }
                finally { Marshal.FreeHGlobal(buffer); }
            }
            throw new InvalidOperationException("Unexpectedly large job process list");
        }

        public JobSnapshot Snapshot()
        {
            if (disposed) throw new ObjectDisposedException("WindowsMemoryJob");
            ExtendedLimits limits; Accounting accounting; uint returned;
            if (!QueryLimits(job, 9, out limits, (uint)Marshal.SizeOf<ExtendedLimits>(), out returned))
                throw NativeError("Query job limits");
            if (!QueryAccounting(job, 1, out accounting, (uint)Marshal.SizeOf<Accounting>(), out returned))
                throw NativeError("Query job accounting");
            int[] ids = ReadProcessIds(); long privateBytes = 0, workingSetBytes = 0;
            foreach (int id in ids)
            {
                try
                {
                    using (Process child = Process.GetProcessById(id))
                    { child.Refresh(); privateBytes += child.PrivateMemorySize64; workingSetBytes += child.WorkingSet64; }
                }
                catch (ArgumentException) { } // Process exited between kernel enumeration and lookup.
                catch (InvalidOperationException) { }
            }
            uint exitCode = 259;
            bool exited = process != IntPtr.Zero && WaitForSingleObject(process, 0) == 0;
            if (process != IntPtr.Zero && !GetExitCodeProcess(process, out exitCode)) throw NativeError("GetExitCodeProcess");
            return new JobSnapshot {
                ProcessIds = ids, PrivateBytes = privateBytes, WorkingSetBytes = workingSetBytes,
                KernelPeakJobMemoryBytes = limits.PeakJobMemoryUsed.ToUInt64(),
                TotalAssignedProcesses = accounting.TotalProcesses, RootExited = exited, RootExitCode = exitCode
            };
        }

        public void Terminate(uint code)
        {
            if (disposed) return;
            if (!TerminateJobObject(job, code)) throw NativeError("TerminateJobObject");
        }

        public void Dispose()
        {
            if (disposed) return;
            disposed = true;
            // Closing the final job handle terminates any surviving descendants.
            if (job != IntPtr.Zero) { CloseHandle(job); job = IntPtr.Zero; }
            if (process != IntPtr.Zero) { CloseHandle(process); process = IntPtr.Zero; }
            GC.SuppressFinalize(this);
        }
        ~WindowsMemoryJob() { Dispose(); }
    }
}
